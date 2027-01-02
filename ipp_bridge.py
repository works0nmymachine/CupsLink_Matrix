"""Public IPP subset for CUPSLink. Native cupsd retains filtering, USB and spooling."""
import asyncio
from collections import deque
import http.client
import re
import socket
import struct
import tempfile
import time
from urllib.parse import urlsplit
from starlette.requests import Request
from starlette.responses import Response

# Volatile diagnostics, no document names or contents. Admin endpoint only.
recent=deque(maxlen=32)
STANDARD='/ipp/print'
SOCKET='/run/cups/cups.sock'
PORT=8631
MAX_FILE=128*1024*1024
MAX_HEADER=256*1024
# RFC 8011. Never relay arbitrary CUPS administration, file URLs or credentials.
PRINT,VALIDATE,CREATE,SEND,CANCEL,GET_JOB,GET_PRINTER=2,4,5,6,8,9,11
OPS={PRINT,VALIDATE,CREATE,SEND,CANCEL,GET_JOB,GET_PRINTER}
QUEUE=re.compile(r'/(printers|classes)/([A-Za-z0-9_][A-Za-z0-9._-]{0,126})')
JOB=re.compile(r'/jobs/([1-9][0-9]{0,9})')
# A laptop with IPP Everywhere sends PlainDraft. The Epson filter only knows PLAIN_DRAFT.
# It stops without output on any other name, while CUPS still reports the job as completed.
PAPER=re.compile(rb'(Plain|Pmmatt|Platina|Pmphoto|Psglos|Env)(Draft|Normal|High)')
class Denied(ValueError): pass

class Native(http.client.HTTPConnection):
    def connect(self):
        self.sock=socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(SOCKET)

def fields(data):
    """Walk length-delimited IPP values, stopping before any document bytes."""
    if len(data)<9 or data[0:2] not in (b'\1\0',b'\1\1',b'\2\0',b'\2\1',b'\2\2'):
        raise ValueError('IPP version')
    pos=8
    group=0
    key=b''
    while pos<len(data):
        start=pos
        tag=data[pos]
        pos+=1
        if tag==3:
            yield start,pos,group,tag,b'',b''
            return
        if tag<16:
            group=tag
            key=b''
            yield start,pos,group,tag,key,b''
            continue
        if tag==127: pos+=4
        size=int.from_bytes(data[pos:pos+2],'big')
        pos+=2
        if size:
            key=data[pos:pos+size].lower()
            if b'\x00' in key: raise Denied('invalid name')
        pos+=size
        n=int.from_bytes(data[pos:pos+2],'big')
        pos+=2
        end=pos+n
        if end>len(data): break
        yield start,end,group,tag,key,data[pos:end]
        pos=end
    raise ValueError('Incomplete IPP header')

def public_capabilities(key,authority,tls,value):
    # RFC 8011 sections 5.4.1-3. Match each URI to security and authentication
    # at the same index. Never suggest a downgrade on an encrypted request.
    schemes=('ipps',) if tls else ('ipps','ipp')
    if key==b'printer-uri-supported':
        path=urlsplit(value.decode()).path
        if not QUEUE.fullmatch(path): raise ValueError('invalid destination URI')
        return [(scheme+'://'+authority+path).encode() for scheme in schemes]
    if key==b'uri-security-supported':
        return [b'tls' if s=='ipps' else b'none' for s in schemes]
    return [b'none']*len(schemes)

def packet(data,authority=None,tls=False,standard_queue=None):
    """Public URLs never expose the internal socket. Leave all binary payloads intact."""
    out=bytearray(data[:8])
    attrs={}
    for start,end,group,tag,key,val in fields(data):
        if tag==3:
            out.append(tag)
            return bytes(out),end,attrs
        if not authority and group in (1,2,9) and key in (b'job-name',b'document-name',b'document-name-supplied'):
            # IPP nameWithoutLanguage / nameWithLanguage, never document bytes.
            text=val
            if tag in (0x35,0x36):
                i=2+int.from_bytes(val[:2],'big')
                text=val[i+2:] if i+2<=len(val) and int.from_bytes(val[i:i+2],'big')==len(val)-i-2 else b''
            if tag in (0x41,0x42,0x35,0x36) and text:
                attrs.setdefault(key,text[:1024].decode('utf-8','replace'))
        if key in (b'printer-uri',b'job-uri',b'job-id'):
            if not authority and group!=1: raise Denied('invalid target group')
            if key in attrs and not authority: raise Denied('duplicate target')
            if key==b'job-id':
                if tag!=0x21 or len(val)!=4: raise ValueError('invalid job id')
                attrs[key]=int.from_bytes(val,'big')
            else:
                if tag!=0x45 or not val or min(val)<33: raise ValueError('invalid URI')
                attrs[key]=urlsplit(val.decode()).path
        if authority and group==4 and (
                (key==b'printer-uri-supported' and tag==0x45) or
                (key in (b'uri-security-supported',b'uri-authentication-supported') and tag==0x44)):
            if data[start+1:start+3]==bytes(2): continue
            for index,v in enumerate(public_capabilities(key,authority,tls,val)):
                k=key if index==0 else b''
                out.extend(struct.pack('!BH',tag,len(k))+k+struct.pack('!H',len(v))+v)
            continue
        if tag==0x45 and (authority or key in (b'printer-uri',b'job-uri')):
            uri=urlsplit(val.decode())
            if uri.scheme in ('ipp','ipps','http','https'):
                if not authority and (uri.scheme not in ('ipp','ipps') or uri.query or uri.fragment):
                    raise Denied('invalid target')
                scheme=('ipp' if uri.scheme.startswith('ipp') else 'http')
                if authority and (tls or scheme=='http'): scheme+='s'
                addr=authority or 'localhost:8631'
                route=uri.path
                if standard_queue and key==b'printer-uri' and route==STANDARD:
                    route=standard_queue
                v=(scheme+'://'+addr+route).encode()
                out.extend(data[start:end-len(val)-2]+struct.pack('!H',len(v))+v)
                continue
            if not authority: raise Denied('invalid URI')
        if authority and key==b'uri-security-supported' and tag==0x44:
            security=b'tls' if tls else b'none'
            out.extend(data[start:end-len(val)-2]+struct.pack('!H',len(security))+security)
            continue
        if authority and key==b'operations-supported' and tag==0x23 and int.from_bytes(val,'big') not in OPS:
            # Preserve the first (named) value slot if a server advertises extensions first.
            if data[start+1:start+3]==b'\0\0': continue
            out.extend(data[start:end-4]+struct.pack('!I',PRINT))
            continue
        if not authority and group==2 and key==b'mediatype' and tag in (0x42,0x44):
            paper=PAPER.fullmatch(val)
            if paper:
                v=(paper[1]+b'_'+paper[2]).upper()
                out.extend(data[start:end-len(val)-2]+struct.pack('!H',len(v))+v)
                continue
        out.extend(data[start:end])

def forward(path,header,body,length):
    conn=Native('localhost',timeout=90)
    try:
        conn.putrequest('POST',path,skip_host=True,skip_accept_encoding=True)
        conn.putheader('Host','localhost:8631')
        conn.putheader('Content-Type','application/ipp')
        conn.putheader('Content-Length',str(len(header)+length))
        conn.endheaders(header)
        if length: conn.send(body)
        response=conn.getresponse()
        if response.status!=200 or response.getheader('Content-Type','').split(';')[0]!='application/ipp':
            raise OSError('CUPS HTTP '+str(response.status))
        return response.read(4*1024*1024+1)
    finally: conn.close()

def destinations(conn):
    queues=conn.getPrinters()
    classes=conn.getClasses()
    shared={k for k,v in queues.items() if v.get('printer-is-shared') and k not in classes}
    paths={'/printers/'+q for q in shared}
    for name,members in classes.items():
        if isinstance(members,list) and len(members)==1 and members[0] in shared and queues.get(name,{}).get('printer-is-shared'):
            paths.add('/classes/'+name)
    return paths

class Bridge:
    def __init__(self,web,connection,address,record=None,standard=None):
        self.standard=standard
        self.record=record
        self.web=web
        self.connection=connection
        self.addr=address
        self.owners={}
        self.slots=asyncio.Semaphore(4)

    def dispatch(self,body,size,path,ip,tls):
        body.seek(0)
        data=body.read(MAX_HEADER)
        op=int.from_bytes(data[2:4],'big')
        if op not in OPS: raise Denied('unsupported operation')
        header,offset,attrs=packet(data)
        if data[8]!=1 or (op not in (PRINT,SEND) and offset!=size): raise ValueError('invalid body')
        queue=attrs.get(b'printer-uri')
        job=attrs.get(b'job-uri')
        jid=attrs.get(b'job-id')
        allowed=None
        if queue==STANDARD or path==STANDARD:
            allowed=destinations(self.connection())
            printers={p for p in allowed if p.startswith('/printers/')}
            target='/printers/'+(self.standard or '')
            if printers!={target} or not QUEUE.fullmatch(target):
                raise Denied('no unique standard queue')
            if queue==STANDARD:
                header,offset,_=packet(data,standard_queue=target)
                queue=target
            if path==STANDARD: path=target
        if job is not None:
            if not JOB.fullmatch(job) or jid is not None or queue is not None: raise Denied('job URI')
            jid=int(job.split('/')[-1])
        if op in (GET_JOB,SEND,CANCEL):
            owner=self.owners.get(jid)
            if not owner or owner[0]!=ip or owner[2]<time.monotonic(): raise Denied('unknown job')
            if queue is not None and queue!=owner[1]: raise Denied('wrong printer')
            queue=owner[1]
        elif job is not None or jid is not None: raise Denied('unexpected job')
        if not queue or not QUEUE.fullmatch(queue) or path not in ('/',queue,'/jobs','/jobs/'+str(jid)):
            raise Denied('target')
        if path.startswith('/jobs') and not jid: raise Denied('missing job')
        if allowed is None: allowed=destinations(self.connection())
        if queue not in allowed: raise Denied('not shared')
        body.seek(offset)
        submitted=int(time.time())
        response=forward(job or queue,header,body,size-offset)
        if response[4:8]!=header[4:8]: raise OSError('Invalid CUPS response')
        result,_,reply=packet(response,self.addr+':8631',tls)
        if op in (PRINT,CREATE) and response[2]==0:
            job_uri=JOB.fullmatch(reply.get(b'job-uri',''))
            number=reply.get(b'job-id') or (int(job_uri[1]) if job_uri else None)
            if not number: return result
            now=time.monotonic()
            if len(self.owners)>=4096:
                self.owners={i:v for i,v in list(self.owners.items())[-3072:] if v[2]>now}
            self.owners[number]=(ip,queue,now+86400,submitted)
        elif op==SEND and response[2]==0:
            number=jid
            submitted=owner[3]
        else:
            return result
        if self.record:
            try:
                self.record(queue.rsplit('/',1)[1],number,submitted,
                            attrs.get(b'document-name') or attrs.get(b'document-name-supplied',''),
                            attrs.get(b'job-name',''),ip=ip)
            except Exception:
                # A logging problem must never trigger resubmission of an accepted job.
                import logging
                logging.getLogger('uvicorn.error').warning('Naam opslaan mislukt voor CUPS #%d',number)
        return result

    async def __call__(self,scope,receive,send):
        if scope['type']!='http': return await self.web(scope,receive,send)
        req=Request(scope,receive)
        tls=scope['scheme']=='https'
        if req.headers.get('content-type','').split(';')[0].strip().lower()!='application/ipp':
            return await self.web(scope,receive,send)
        if req.method!='POST' or req.headers.get('origin') or req.headers.get('content-encoding'):
            return await Response(status_code=403)(scope,receive,send)
        operation=0
        try:
            if self.slots.locked(): return await Response(status_code=503)(scope,receive,send)
            async with self.slots:
                with tempfile.SpooledTemporaryFile(max_size=1024*1024) as body:
                    size=0
                    chunks=req.stream()
                    while True:
                        try: chunk=await asyncio.wait_for(anext(chunks),60)
                        except StopAsyncIteration: break
                        size+=len(chunk)
                        if size>MAX_FILE: return await Response(status_code=413)(scope,receive,send)
                        body.write(chunk)
                    body.seek(2)
                    operation=int.from_bytes(body.read(2),'big')
                    result=await asyncio.to_thread(self.dispatch,body,size,scope['path'],req.client.host,tls)
                    reply=Response(result,media_type='application/ipp')
        except asyncio.TimeoutError: reply=Response(status_code=408)
        except Denied: reply=Response(status_code=403)
        except ValueError: reply=Response(status_code=400)
        except (OSError,RuntimeError,http.client.HTTPException): reply=Response(status_code=502)
        if req.client.host!=self.addr:
            result_code='HTTP '+str(reply.status_code)
            if reply.status_code==200:
                code=int.from_bytes(reply.body[2:4],'big')
                result_code='IPP OK' if code<256 else f'IPP 0x{code:04x}'
            label={GET_PRINTER:'Printergegevens',PRINT:'Afdruk',CREATE:'Opdracht maken',SEND:'Document',
                   GET_JOB:'Status',CANCEL:'Annuleren',VALIDATE:'Controle'}.get(operation,'IPP-verzoek')
            recent.appendleft(dict(operation=label,ts=int(time.time()),ip=req.client.host,protocol='IPPS' if tls else 'IPP',
                                   path=scope['path'] if QUEUE.fullmatch(scope['path']) or scope['path'] in ('/',STANDARD) else '…',
                                   result=result_code))
        await reply(scope,receive,send)
