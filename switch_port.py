"""Reversible CUPS network cutover on the Ubuntu host."""
import http.client
import ipaddress
import json
from pathlib import Path
import re
import socket
import ssl
import struct
import subprocess
import sys
import time

def check_jobs(c):
    jobs=c.getJobs(which_jobs='not-completed',requested_attributes=[
        'job-id','job-printer-uri','job-state','job-state-reasons'])
    if not jobs: return
    from urllib.parse import urlsplit
    states={3:'Wacht',4:'Vastgehouden',5:'Bezig',6:'Gestopt'}
    lines=['Nog niet overgeschakeld. Deze CUPS-opdrachten staan open op de server:']
    for number,j in sorted(jobs.items()):
        queue=urlsplit(j.get('job-printer-uri','')).path.split('/')[-1]
        reason=j.get('job-state-reasons',[])
        if isinstance(reason,str): reason=[reason]
        detail=', '.join(r for r in reason if r!='none')
        lines.append(f"  {queue or 'CUPS'}-{number} · {states.get(j.get('job-state'),'Onbekend')}"+(' · '+detail if detail else ''))
    lines.append('Controleer op Matrix met lpstat -W not-completed -o en lpstat -p. Er is niets geannuleerd.')
    lines.append('Voer sudo bash update-portal.sh opnieuw uit zodra de wachtrij leeg is.')
    raise SystemExit(chr(10).join(lines))

def internal(raw):
    raw=re.sub(r'(</Policy>\s*\n)JobPrivateValues none\s*\Z',r'\1# JobPrivateValues none\n',raw)
    lines=[]
    for line in raw.splitlines():
        parts=line.split('#',1)[0].split()
        if not parts:
            lines.append(line)
            continue
        key=parts[0].lower()
        if key in ('listen','port','ssllisten','sslport'):
            if len(parts)!=2: raise ValueError('Controleer Listen in cupsd.conf')
            if parts[1] in ('/run/cups/cups.sock','/var/run/cups/cups.sock'): continue
            if parts[1].startswith('/') or parts[1].split(':')[-1] not in ('631','ipp'):
                raise ValueError('Afwijkende listener, controleer eerst '+line)
            lines.append('# CUPSLink tijdelijk uitgeschakeld · '+line)
        elif key in ('webinterface','browselocalprotocols','browsewebif'):
            if line not in ('WebInterface No','BrowseLocalProtocols none','BrowseWebIF No'):
                lines.append('# CUPSLink · '+line)
        else: lines.append(line)
    return ('Listen /run/cups/cups.sock\nWebInterface No\nBrowseLocalProtocols none\nBrowseWebIF No\n'
            +'\n'.join(lines)+'\n')

def lan(address,links):
    for link in links:
        for a in link.get('addr_info',[]):
            if a.get('family')=='inet' and a['local']==address:
                iface=link['ifname']
                ip=ipaddress.IPv4Interface(address+'/'+str(a['prefixlen']))
                if (not re.fullmatch(r'[a-zA-Z0-9_.-]+',iface) or not any(ip.network.subnet_of(ipaddress.ip_network(net))
                    for net in ('192.168.0.0/16','172.16.0.0/12','10.0.0.0/8'))):
                    raise ValueError('Gebruik een privé LAN-adres')
                return f'PRINT_INTERFACE={iface}\nPRINT_LAN={ip.network}\n'
    raise ValueError('Serveradres ontbreekt op het LAN')

def probe(address,queue):
    # RFC 8011 Get-Printer-Attributes only. No test pages or printer changes.
    def attr(tag,key,v):
        return struct.pack('!BH',tag,len(key))+key+struct.pack('!H',len(v))+v
    target='/printers/'+queue
    cert=Path('/etc/cupslink/server.crt').read_text()
    ctx=ssl.create_default_context(cadata=cert)
    for scheme in ('ipp','ipps'):
        if scheme=='ipps':
            c=http.client.HTTPSConnection(address,8631,timeout=6,context=ctx)
            c.request('GET','/')
            r=c.getresponse()
            if r.status!=200 or b'CUPSLink' not in r.read(): raise RuntimeError('HTTPS-controle mislukt')
        else: c=http.client.HTTPConnection(address,8631,timeout=6)
        uri=(scheme+'://'+address+':8631'+target).encode()
        message=(struct.pack('!HHIB',0x0101,11,101,1)+attr(71,b'attributes-charset',b'utf-8')
                 +attr(72,b'attributes-natural-language',b'en')+attr(69,b'printer-uri',uri)+b'\x03')
        c.request('POST',target,message,{'Content-Type':'application/ipp'})
        r=c.getresponse()
        data=r.read()
        c.close()
        if r.status!=200 or len(data)<9 or data[2]!=0 or data[4:8]!=message[4:8] or uri not in data:
            raise RuntimeError(f'{scheme} controle mislukt · HTTP {r.status} · IPP {data[:8].hex()}')

if __name__=='__main__':
    mode,address=sys.argv[1:3]
    if mode=='prepare':
        config=Path(sys.argv[3])
        config.write_text(internal(config.read_text()))
        print(lan(address,json.loads(subprocess.check_output(['ip','-j','-4','addr','show']))),end='')
    elif mode=='check':
        for retry in range(10):
            try:
                probe(address,sys.argv[3])
                break
            except (OSError,http.client.HTTPException,RuntimeError):
                if retry==9: raise
                time.sleep(1)
        if subprocess.check_output(['ss','-H','-ltn','sport = :631']).strip():
            raise SystemExit('Poort 631 luistert nog.')
        print('HTTPS, IPP en IPPS op 8631 gecontroleerd. TCP 631 staat uit.')
