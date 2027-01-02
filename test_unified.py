import os
import asyncio
import http.client
import http.server
import ipaddress
import socket
import socketserver
import ssl
import struct
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

os.environ.setdefault('STATE_DIRECTORY',tempfile.mkdtemp())
import ipp_bridge as ipp
import unified
import switch_port

def field(tag,key,value):
    return struct.pack('!BH',tag,len(key))+key+struct.pack('!H',len(value))+value
def uri(key,value): return field(69,key,value.encode())
def jobid(n): return field(33,b'job-id',struct.pack('!I',n))
def message(op=11,q='Epson',extra=b'',payload=b''):
    target=uri(b'printer-uri','ipp://matrix.local:8631/printers/'+q) if q else b''
    return struct.pack('!HHIB',257,op,21,1)+field(71,b'attributes-charset',b'utf-8')+field(72,b'attributes-natural-language',b'en')+target+extra+b'\3'+payload

class Scheduler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_POST(self):
        data=self.rfile.read(int(self.headers['content-length']))
        self.server.calls.append((self.path,self.headers,data))
        reply=data[:2]+b'\0\0'+data[4:8]+b'\1'+field(71,b'attributes-charset',b'utf-8')
        if data[3]==11:
            reply+=bytes([4])+field(68,b'uri-authentication-supported',b'none')+field(68,b'uri-security-supported',b'none')
            reply+=uri(b'printer-uri-supported','ipp://localhost:631/printers/Epson')
        else:
            reply+=b'\2'+jobid(140)+uri(b'job-uri','ipp://localhost:631/jobs/140')
        reply+=b'\3'
        self.send_response(200)
        self.send_header('Content-Type','application/ipp')
        self.send_header('Content-Length',str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)

class Unified(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        loc=Path(tmp.name)
        sock=str(loc/'cups.sock')
        try:
            self.server=socketserver.UnixStreamServer(sock,Scheduler)
            p=patch.object(ipp,'SOCKET',sock)
        except PermissionError:
            # Some test runners permit loopback TCP but disable filesystem sockets.
            self.server=socketserver.TCPServer(('127.0.0.1',0),Scheduler)
            addr=self.server.server_address
            def connect(conn): conn.sock=socket.create_connection(addr,timeout=4)
            p=patch.object(ipp.Native,'connect',connect)
        self.server.calls=[]
        threading.Thread(target=self.server.serve_forever,args=(.02,),daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        p.start()
        self.addCleanup(p.stop)
        self.c=Mock()
        self.c.getPrinters.return_value={'Epson':{'printer-is-shared':True},'Secret':{}}
        self.c.getClasses.return_value={}
        async def home(scope,receive,send):
            await ipp.Response('CUPSLink')(scope,receive,send)
        self.bridge=ipp.Bridge(home,lambda:self.c,'127.0.0.1')
        cert=loc/'cert'
        key=loc/'key'
        await asyncio.to_thread(subprocess.run,['openssl','req','-x509','-newkey','rsa:2048','-nodes',
            '-keyout',key,'-out',cert,'-days','1','-subj','/CN=localhost','-addext','subjectAltName=IP:127.0.0.1'],
            check=True,capture_output=True)
        self.ctx=ssl.create_default_context(cafile=str(cert))
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cert,key)
        sock=socket.create_server(('127.0.0.1',0))
        self.port=sock.getsockname()[1]
        self.task=asyncio.create_task(unified.listen(sock,ctx,self.bridge,ipaddress.ip_network('127.0.0.0/8')))
    async def asyncTearDown(self):
        self.task.cancel()
        try: await self.task
        except asyncio.CancelledError: pass

    def request(self,data=None,path='/printers/Epson',tls=False):
        c=(http.client.HTTPSConnection('127.0.0.1',self.port,context=self.ctx,timeout=4) if tls else
           http.client.HTTPConnection('127.0.0.1',self.port,timeout=4))
        try:
            if data is None: c.request('GET',path)
            else: c.request('POST',path,data,{'Content-Type':'application/ipp','Cookie':'cl=private'})
            r=c.getresponse()
            return r.status,r.read()
        finally: c.close()

    async def test_protocols(self):
        self.assertEqual(await asyncio.to_thread(self.request,None,'/',True),(200,b'CUPSLink'))
        self.assertEqual(await asyncio.to_thread(self.request,None,'/'),(200,b'CUPSLink'))
        for tls in (False,True):
            code,reply=await asyncio.to_thread(self.request,message(),tls=tls)
            self.assertEqual(code,200)
            self.assertIn((b'ipps' if tls else b'ipp')+b'://127.0.0.1:8631/printers/Epson',reply)
            attrs={}
            for _,_,group,_,key,val in ipp.fields(reply):
                if group==4: attrs.setdefault(key,[]).append(val)
            target=b'://127.0.0.1:8631/printers/Epson'
            self.assertEqual(attrs[b'printer-uri-supported'],[b'ipps'+target,b'ipp'+target][:1 if tls else 2])
            self.assertEqual(attrs[b'uri-security-supported'],[b'tls'] if tls else [b'tls',b'none'])
            self.assertEqual(attrs[b'uri-authentication-supported'],[b'none']*(1 if tls else 2))
            self.assertNotIn(b'localhost',reply)
            self.assertNotIn('Cookie',self.server.calls[-1][1])

    async def test_android_standard_path(self):
        self.bridge.standard='Epson'
        self.bridge.addr='192.168.2.24'
        target=uri(b'printer-uri','ipp://192.168.2.24:8631/ipp/print')
        for tls in [False,True]:
            code,r=await asyncio.to_thread(self.request,message(11,None,target),'/ipp/print',tls)
            self.assertEqual(code,200)
            self.assertIn(b':8631/printers/Epson',r)
            self.assertEqual(self.server.calls[-1][0],'/printers/Epson')
            self.assertIn(b'ipp://localhost:8631/printers/Epson',self.server.calls[-1][2])
            self.assertEqual(ipp.recent[0]['result'],'IPP OK')
            self.assertEqual(ipp.recent[0]['operation'],'Printergegevens')
            self.assertEqual(ipp.recent[0]['protocol'],'IPPS' if tls else 'IPP')
        payload=b'%PDF-1.6 original data'
        code,_=await asyncio.to_thread(self.request,message(2,None,target,payload),'/ipp/print')
        self.assertEqual(code,200)
        self.assertTrue(self.server.calls[-1][2].endswith(payload))
        self.assertEqual(ipp.recent[0]['operation'],'Afdruk')
        self.assertNotIn('original data',str(ipp.recent))
        for printers in [{'Epson':{},'Laser':{'printer-is-shared':True}},
                         {'Epson':{'printer-is-shared':True},'Laser':{'printer-is-shared':True}}]:
            self.c.getPrinters.return_value=printers
            code,_=await asyncio.to_thread(self.request,message(2,None,target,payload),'/ipp/print')
            self.assertEqual(code,403)
        self.assertEqual(len(self.server.calls),3)

    async def test_submit_once(self):
        payload=b'%PDF-1.6\n'+bytes(range(256))*5000
        code,r=await asyncio.to_thread(self.request,message(2,payload=payload))
        self.assertEqual(code,200)
        self.assertIn(b'ipp://127.0.0.1:8631/jobs/140',r)
        self.assertEqual(len(self.server.calls),1)
        self.assertTrue(self.server.calls[0][2].endswith(payload))
        self.assertIn(b'ipp://localhost:8631/printers/Epson',self.server.calls[0][2])
        self.assertEqual((await asyncio.to_thread(self.request,message(9,None,uri(b'job-uri','ipp://matrix.local:8631/jobs/140')),'/jobs/140'))[0],200)

    async def test_paper_names(self):
        for sent,expected in ((b'PlainDraft',b'PLAIN_DRAFT'),(b'PmphotoHigh',b'PMPHOTO_HIGH'),
                              (b'PLAIN_HIGH',b'PLAIN_HIGH'),(b'PlainOther',b'PlainOther')):
            extra=b'\2'+field(0x42,b'MediaType',sent)+field(0x42,b'PageSize',b'A4')
            code,_=await asyncio.to_thread(self.request,message(2,extra=extra,payload=b'%PDF PlainDraft'))
            self.assertEqual(code,200)
            self.assertIn(b'\2'+field(0x42,b'MediaType',expected)+field(0x42,b'PageSize',b'A4')+b'\3%PDF PlainDraft',self.server.calls[-1][2])

    async def test_create_send(self):
        self.assertEqual((await asyncio.to_thread(self.request,message(5)))[0],200)
        self.assertEqual((await asyncio.to_thread(self.request,message(6,extra=jobid(140),payload=b'test')))[0],200)
        self.assertEqual(len(self.server.calls),2)
        self.assertTrue(self.server.calls[-1][2].endswith(b'test'))

    async def test_document_names(self):
        save=self.bridge.record=Mock()
        title=field(66,b'job-name',b'Test Page')
        self.assertEqual((await asyncio.to_thread(self.request,message(5,extra=title)))[0],200)
        self.assertEqual(save.call_args.args[3:],('','Test Page'))
        created=save.call_args.args[2]
        doc='Factuur maart é.pdf'.encode()
        extra=jobid(140)+field(54,b'document-name',b'\0\2nl'+struct.pack('!H',len(doc))+doc)
        self.assertEqual((await asyncio.to_thread(self.request,message(6,extra=extra,payload=b'data')))[0],200)
        self.assertEqual(save.call_args.args,('Epson',140,created,doc.decode(),''))
        self.assertEqual(save.call_args.kwargs,dict(ip='127.0.0.1'))
        more=bytes([2])+field(66,b'job-name',b'Android')+field(65,b'document-name-supplied',b'Notes.pdf')
        self.assertEqual((await asyncio.to_thread(self.request,message(2,extra=more,payload=b'original')))[0],200)
        self.assertEqual(save.call_args.args[3:],('Notes.pdf','Android'))
        save.side_effect=OSError('DB')
        self.assertEqual((await asyncio.to_thread(self.request,message(2,extra=title,payload=b'original')))[0],200)
        self.assertEqual(len(self.server.calls),4)
        self.assertTrue(self.server.calls[-1][2].endswith(b'original'))

    async def test_boundaries(self):
        for body,path in [(message(0x4003),'/admin/'),(message(3),'/printers/Epson'),(message(8,extra=jobid(140)),'/printers/Epson'),
                          (message(q='Secret'),'/printers/Secret'),(message(),'/printers/Other'),(message()[:-2],'/printers/Epson'),
                          (message(extra=uri(b'printer-uri','ipp://localhost/printers/Secret')),'/printers/Epson')]:
            self.assertIn((await asyncio.to_thread(self.request,body,path))[0],(400,403))
        self.assertFalse(self.server.calls)

class Config(unittest.TestCase):
    def test_targets_and_tls(self):
        for extra in [b'\x02'+jobid(140),uri(b'job-uri',''),uri(b'printer-uri\0','ipp://localhost/printers/Secret')]:
            with self.assertRaises(ValueError): ipp.packet(message(extra=extra))
        response=message(extra=field(68,b'uri-security-supported',b'none'))
        self.assertIn(b'tls',ipp.packet(response,'matrix:8631',True)[0])

    def test_migration_reports_pending(self):
        c=Mock()
        c.getJobs.return_value={140:{'job-state':4,'job-printer-uri':'ipp://localhost/printers/Epson',
                                     'job-state-reasons':['job-hold-until-specified']}}
        with self.assertRaisesRegex(SystemExit,'Epson-140 · Vastgehouden · job-hold-until-specified'):
            switch_port.check_jobs(c)
        self.assertIn('job-id',c.getJobs.call_args.kwargs['requested_attributes'])
        c.cancelJob.assert_not_called()
        c.getJobs.return_value={}
        switch_port.check_jobs(c)

    def test_keep_waiting_usb_job(self):
        c=Mock()
        j={'job-state':3,'job-printer-uri':'ipp://localhost/printers/Epson'}
        c.getJobs.return_value={141:j}
        self.assertEqual(switch_port.check_jobs(c,'Epson'),{141})
        c.getJobAttributes.return_value=j
        switch_port.verify_jobs(c,'Epson',[141])
        c.getJobAttributes.assert_called_once_with(141)
        c.printFile.assert_not_called()
        c.cancelJob.assert_not_called()
        for change in [{'job-state':5},{'job-state-reasons':['job-incoming']},
                       {'job-printer-uri':'ipp://localhost/classes/Old'},{'job-printer-uri':''}]:
            c.getJobs.return_value={141:{**j,**change}}
            with self.assertRaises(SystemExit): switch_port.check_jobs(c,'Epson')
        for change in [{'job-state':7},{'job-state':8},{'job-printer-uri':'ipp://localhost/printers/Other'}]:
            c.getJobAttributes.return_value={**j,**change}
            with self.assertRaises(SystemExit): switch_port.verify_jobs(c,'Epson',[141])

    def test_portal_upgrade_while_printing(self):
        c=Mock()
        job={'job-state':5,'job-state-reasons':'job-printing',
             'job-printer-uri':'ipp://localhost/printers/Epson'}
        c.getJobs.return_value={143:job}
        with self.assertRaises(SystemExit): switch_port.check_jobs(c,'Epson')
        self.assertEqual(switch_port.check_jobs(c,'Epson',portal_only=True),{143})
        for change in [{'job-state-reasons':['job-incoming','job-printing']},
                       {'job-printer-uri':'ipp://localhost/classes/Old'},
                       {'job-state-reasons':[]},{'job-state':4}]:
            c.getJobs.return_value={143:{**job,**change}}
            with self.assertRaises(SystemExit): switch_port.check_jobs(c,'Epson',portal_only=True)
        c.cancelJob.assert_not_called()
        c.printFile.assert_not_called()

    def test_internal(self):
        raw='Port 631\nListen [::]:631\nListen /run/cups/cups.sock\nWebInterface Yes\n<Location />\n  Allow @LOCAL\n</Location>\n'
        after=switch_port.internal(raw)
        self.assertEqual(after.count('Listen /run/cups/cups.sock'),1)
        self.assertEqual(after,switch_port.internal(after))
        self.assertIn('Allow @LOCAL',after)
        self.assertNotIn('631','\n'.join(l for l in after.splitlines() if not l.startswith('#')))
        with self.assertRaises(ValueError): switch_port.internal('Listen 10.1.1.2:9090')
    def test_network(self):
        link={'ifname':'enp2s0','addr_info':[dict(local='192.168.2.24',prefixlen=24,family='inet')]}
        self.assertIn('PRINT_LAN=192.168.2.0/24',switch_port.lan('192.168.2.24',[link]))
        with self.assertRaises(ValueError): switch_port.lan('127.0.0.1',[link])
    def test_avahi(self):
        q=dict(info='Epson thuis',name='Epson',alias='Old')
        attrs={'document-format-supported':['application/pdf','image/urf'],'urf-supported':['V1.4','CP1']}
        name,txt=unified.records(q,attrs,'matrix','192.168.2.24')
        self.assertEqual(name,'Epson thuis @ matrix')
        self.assertIn('rp=printers/Epson',txt)
        self.assertIn('printer-type=0x2',txt)
        self.assertFalse(any(t.startswith('mopria-certified=') for t in txt))
        attrs['mopria-certified']='1.3'
        self.assertIn('mopria-certified=1.3',unified.records(q,attrs,'matrix','192.168.2.24')[1])
        q['printerType']=0x100C
        _,txt=unified.records(q,attrs,'matrix','192.168.2.24')
        self.assertIn('printer-type=0x100E',txt)
        attrs['printer-type']=0x100E
        _,txt=unified.records(q,attrs,'matrix','192.168.2.24')
        self.assertEqual(txt.count('printer-type=0x100E'),1)
        self.assertNotIn('Old',str(txt))
        group=Mock()
        unified.publish(group,2,[(name,txt)])
        self.assertEqual([x.args[4] for x in group.AddService.call_args_list],['_ipp._tcp','_ipps._tcp'])
        self.assertTrue(all(x.args[7]==8631 for x in group.AddService.call_args_list))
        for call in group.AddService.call_args_list:
            self.assertIn(b'printer-type=0x100E',[bytes(v) for v in call.args[8]])

class Certificate(unittest.TestCase):
    def test_hostname_in_certificate(self):
        import subprocess,tempfile
        from pathlib import Path
        script=Path(__file__).with_name('certificate.sh')
        def make(tmp,subject):
            subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','365','-keyout',tmp+'/server.key','-out',tmp+'/server.crt',
                            '-subj',subject,'-addext','subjectAltName=IP:192.0.2.1'],check=True,capture_output=True)
            return Path(tmp,'server.crt').read_bytes(),Path(tmp,'server.key').read_bytes()
        run=lambda tmp,name='matrix.local': subprocess.run(['bash',str(script),tmp,'192.0.2.1',name],check=True,capture_output=True,text=True).stdout
        with tempfile.TemporaryDirectory() as tmp:
            old,key=make(tmp,'/CN=CUPSLink')
            run(tmp,'bad name.local')
            self.assertEqual(Path(tmp,'server.crt').read_bytes(),old)
            self.assertIn('Nieuw certificaat',run(tmp))
            new=Path(tmp,'server.crt').read_bytes()
            text=subprocess.run(['openssl','x509','-noout','-ext','subjectAltName'],input=new,capture_output=True,check=True).stdout.decode()
            for value in ('DNS:matrix.local','DNS:matrix,','IP Address:192.0.2.1'): self.assertIn(value,text)
            self.assertEqual(Path(tmp,'server.key').read_bytes(),key)
            # Later than the 10-year certificate of cupsd, which laptops may still remember.
            subprocess.run(['openssl','x509','-noout','-checkend',str(3650*86400)],input=new,check=True,capture_output=True)
            self.assertEqual(run(tmp),'')
            self.assertEqual(Path(tmp,'server.crt').read_bytes(),new)
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()),['server.crt','server.key'])
        with tempfile.TemporaryDirectory() as tmp:
            own,_=make(tmp,'/CN=example.test')
            self.assertIn('Eigen certificaat',run(tmp))
            self.assertEqual(Path(tmp,'server.crt').read_bytes(),own)
