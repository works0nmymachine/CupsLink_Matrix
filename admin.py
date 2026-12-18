"""One fixed maintenance operation per systemd socket connection."""
import os,sys,subprocess,re,shutil,tempfile,time
from pathlib import Path
conf=Path('/etc/cups/cupsd.conf')
def run(*args):
    p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=10)
    print(p.stdout.decode(errors='replace')[-32000:] or ('Gelukt' if not p.returncode else 'Mislukt'))
    return p.returncode==0
def fix():
    import fcntl
    with open('/run/cupslink-fix.lock','w') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        raw=conf.read_bytes()
        new=re.sub(rb'(</Policy>\s*\n)JobPrivateValues none\s*\Z',rb'\1',raw)
        if new==raw: return print('Geen overeenkomende losse slotregel. Niets gewijzigd.')
        with tempfile.TemporaryDirectory(dir='/etc/cups') as tmp:
            candidate=Path(tmp)/'cupsd.conf'
            shutil.copy2(conf,candidate)
            os.chown(candidate,conf.stat().st_uid,conf.stat().st_gid)
            candidate.write_bytes(new)
            if not run('/usr/sbin/cupsd','-t','-c',str(candidate)) or conf.read_bytes()!=raw: return print('Afgebroken')
            backup=conf.with_name('cupsd.conf.cl-'+str(time.time_ns()))
            os.link(conf,backup)
            os.replace(candidate,conf)
            if not run('/usr/sbin/cupsd','-t'):
                os.replace(backup,conf)
                return print('Teruggedraaid')
            print('Opgeslagen. Actief na volgende CUPS-herstart. Back-up',backup)
def usb_sleep(mode,rule=Path('/etc/udev/rules.d/99-cupslink-usb.rules'),devices=Path('/sys/bus/usb/devices')):
    # The rule keeps the choice after a reboot or reconnect.
    rule.write_text('ACTION=="add", SUBSYSTEM=="usb", ATTR{idVendor}=="04b8", ATTR{idProduct}=="08bf", ATTR{power/control}="'+mode+'"\n')
    for path in devices.glob('*/idVendor'):
        dev=path.parent
        if path.read_text().strip()=='04b8' and (dev/'idProduct').read_text().strip()=='08bf': (dev/'power/control').write_text(mode)
    print('USB-slaap '+('toegestaan' if mode=='auto' else 'uitgeschakeld'))
def defaults(args,ppds=Path('/etc/cups/ppd')):
    # Only options and values that the queue's own PPD offers.
    queue,*opts=args or ['']
    ppd=ppds/(queue+'.ppd')
    if not re.fullmatch(r'[\w.-]{1,127}',queue) or not ppd.is_file(): return print('Onbekende printer')
    text=ppd.read_text(errors='replace')
    cmd=['/usr/sbin/lpadmin','-p',queue]
    for o in opts:
        k,_,v=o.partition('=')
        if k not in ('PageSize','MediaType','Ink') or not re.fullmatch(r'[\w.-]{1,40}',v) or not re.search(r'(?m)^\*'+k+' '+re.escape(v)+'[/:]',text): return print('Printer kent '+o[:60]+' niet')
        cmd+=['-o',k+'='+v]
    if not run(*cmd): return False
    saved=ppd.read_text(errors='replace')
    missing=[o.split('=')[0] for o in opts if not re.search(
        r'(?m)^\*Default'+re.escape(o.split('=')[0])+r':\s*'+re.escape(o.split('=')[1])+r'[ \t]*$',saved)]
    if missing:
        print('Niet bevestigd door de CUPS-driver · '+', '.join(missing))
        return False
    print('Gecontroleerd')
    return True
import json
from urllib.parse import urlsplit,unquote

def network_uri(value):
    import socket,ipaddress
    value=value.strip()
    if '://' not in value:
        value='ipp://'+value+('/ipp/print' if '/' not in value else '')
    if len(value)>512 or not re.fullmatch(r'[A-Za-z0-9._:/%~-]+',value):
        raise ValueError('Gebruik een IP-adres, hostnaam of IPP-adres zonder wachtwoord.')
    u=urlsplit(value)
    if u.scheme not in ('ipp','ipps') or not u.hostname or u.port not in (None,631,443):
        raise ValueError('Gebruik ipp:// of ipps:// met poort 631 of 443.')
    try:
        hosts={ipaddress.ip_address(a[4][0]) for a in socket.getaddrinfo(u.hostname,None,socket.AF_INET)}
    except socket.gaierror:
        raise ValueError('Naam niet gevonden. Gebruik het IPv4-adres op het netwerkscherm van de printer.')
    lans=[ipaddress.ip_network(x) for x in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')]
    local=set(subprocess.check_output(['/usr/bin/hostname','-I'],timeout=3,text=True).split())
    if not hosts or any(str(ip) in local or not any(ip in net for net in lans) for ip in hosts):
        raise ValueError('Gebruik het lokale adres van de fysieke printer. Het adres van de printserver kan een lus veroorzaken.')
    path=u.path if u.path and u.path!='/' else '/ipp/print'
    if any(ord(x)<32 for x in unquote(path)): raise ValueError('Ongeldig printerpad.')
    return u.scheme+'://'+u.netloc+path

def usb_devices():
    output=subprocess.check_output(['/usr/sbin/lpinfo','--timeout','5','--include-schemes','usb','-v'],text=True,timeout=9)
    return [s.split()[1] for s in output.splitlines() if s.startswith('direct usb://')]

def drivers():
    result=subprocess.check_output(['/usr/sbin/lpinfo','-m'],text=True,errors='replace',timeout=14)
    return {k:v for line in result.splitlines() for k,_,v in [line.partition(' ')]
            if v and k not in ('raw','everywhere') and not k.startswith(('/','-','driverless:')) and '..' not in k}

def clean_label(value):
    if not isinstance(value,str) or len(value)>100 or any(ord(x)<32 for x in value):
        raise ValueError('Gebruik maximaal 100 tekens op één regel.')
    return value.strip()

alias_file=Path('/etc/cupslink/connections.json')

def aliases():
    return json.loads(alias_file.read_text()) if alias_file.exists() else {}

def change_alias(c,current,name,data):
    if name not in current: raise ValueError('Printer ontbreekt. Vernieuw de pagina.')
    mapping=aliases()
    old=mapping.get(name,'')
    new=data.get('alias','').strip()
    if data.get('previous','')!=old:
        raise ValueError('Verbindingsnaam gewijzigd. Vernieuw de pagina.')
    if new and not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,62}',new):
        raise ValueError('Begin met een letter en gebruik alleen letters, cijfers, - of _.')
    if new and not current[name].get('printer-is-shared'):
        raise ValueError('Schakel eerst delen in via Configureren.')
    classes=c.getClasses()
    if old and old in classes:
        if classes[old]!=[name] or c.getDefault()==old:
            raise ValueError('De bestaande verbinding heeft andere leden of is systeemstandaard.')
        if old==new: return True
        jobs=c.getJobs(which_jobs='not-completed',requested_attributes=['job-id','job-printer-uri'])
        if any(not j.get('job-printer-uri') or unquote(j['job-printer-uri']).rstrip('/').split('/')[-1].casefold()==old.casefold() for j in jobs.values()):
            raise ValueError('Wacht tot de bestaande verbinding geen opdrachten meer heeft.')
    if new and new.casefold() in {key.casefold() for key in [*classes,*current]}:
        raise ValueError('Deze verbindingsnaam is al in gebruik.')
    created=False
    tmp=alias_file.with_suffix('.tmp')
    try:
        if new:
            c.addPrinterToClass(name,new)
            created=True
            c.setPrinterShared(new,True)
            c.enablePrinter(new)
            c.acceptJobs(new)
            if c.getClasses().get(new)!=[name]: raise ValueError('Koppeling kon niet worden gecontroleerd.')
            mapping[name]=new
        else: mapping.pop(name,None)
        tmp.write_text(json.dumps(mapping))
        tmp.chmod(0o644)
        if old in classes:
            c.rejectJobs(old)
            try:
                pending=c.getJobs(which_jobs='not-completed',requested_attributes=['job-id','job-printer-uri'])
                if any(not j.get('job-printer-uri') or unquote(j['job-printer-uri']).rstrip('/').split('/')[-1].casefold()==old.casefold() for j in pending.values()):
                    raise ValueError('Er zijn nieuwe opdrachten. Probeer later opnieuw.')
                c.deleteClass(old)
            except Exception:
                c.acceptJobs(old)
                raise
        os.replace(tmp,alias_file)
    except Exception:
        if created and c.getClasses().get(new)==[name]:
            c.rejectJobs(new)
            if not c.getJobs(which_jobs='not-completed'): c.deleteClass(new)
        raise
    finally:
        tmp.unlink(missing_ok=True)
    return True

def broadcast_settings(raw):
    # Read only global cupsd directives. Do not send access rules to the client.
    options={}
    for line in raw.splitlines():
        parts=line.split('#',1)[0].strip().lower().split()
        if len(parts)>1: options[parts[0]]=parts[1:]
    browsing=options.get('browsing',['no'])[0] in ('yes','on','true','1')
    protocols=options.get('browselocalprotocols',['dnssd'])
    return dict(browsing=browsing,protocols=' '.join(protocols),
                enabled=browsing and bool({'dnssd','all'}.intersection(protocols)))

def broadcast(c,current,name,data):
    if name not in current: raise ValueError('Printer ontbreekt. Vernieuw de pagina.')
    op=data['op']
    if op=='broadcast-info':
        settings=broadcast_settings(conf.read_text())
        settings.update(shared=bool(current[name].get('printer-is-shared')),
                        queues=sorted(k for k,v in current.items() if v.get('printer-is-shared')),
                        installed=Path('/usr/sbin/avahi-daemon').is_file(),
                        active=subprocess.run(['/usr/bin/systemctl','is-active','--quiet','avahi-daemon.service'],
                                              capture_output=True,timeout=4).returncode==0)
        return settings
    if op=='broadcast-start':
        args=['/usr/bin/systemctl','enable','--now','avahi-daemon.service']
    else:
        enabled=data.get('enabled')
        if type(enabled) is not bool: raise ValueError('Kies aan of uit.')
        if c.getJobs(which_jobs='not-completed',requested_attributes=['job-id']):
            raise ValueError('CUPS heeft nog opdrachten. Wacht tot de wachtrij leeg is.')
        args=['/usr/sbin/cupsctl','-h','/run/cups/cups.sock']
        # Leave Listen, access controls, shared flags and the web interface untouched.
        args+=['Browsing=Yes','BrowseLocalProtocols=dnssd'] if enabled else ['BrowseLocalProtocols=none']
    result=subprocess.run(args,capture_output=True,text=True,timeout=15)
    if result.returncode: raise ValueError((result.stderr or 'Wijziging mislukt. Controleer Diagnose.')[:350])
    return True

def manage(data):
    import cups,fcntl
    op=data['op']
    if op=='usb': return usb_devices()
    if op=='drivers': return drivers()
    name=data['name']
    if not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,126}',name):
        raise ValueError('Gebruik voor de wachtrij letters, cijfers, punten, streepjes of underscores.')
    with open('/run/cupslink-printer.lock','w') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        c=cups.Connection(host='/run/cups/cups.sock')
        current=c.getPrinters()
        if op in ('broadcast-info','broadcast-start','broadcast-set'): return broadcast(c,current,name,data)
        if op in ('names','default'):
            if name not in current or name in c.getClasses():
                raise ValueError('Kies een bestaande printerwachtrij.')
            if op=='default':
                c.setDefault(name)
                if c.getDefault()!=name: raise ValueError('CUPS bevestigt de standaardprinter niet.')
            else:
                label=clean_label(data['label'])
                if not label: raise ValueError('Vul de netwerknaam in.')
                c.setPrinterInfo(name,label)
            return True
        if op=='alias': return change_alias(c,current,name,data)
        if op in ('edit','remove') and name in aliases() and (op=='remove' or data.get('shared') is not True):
            raise ValueError('Verwijder eerst de korte verbindingsnaam via Naam wijzigen.')
        args=['/usr/sbin/lpadmin','-p',name]
        if op=='add':
            uri=data['uri']
            if name.casefold() in {k.casefold() for k in [*current,*c.getClasses()]}:
                raise ValueError('Deze wachtrijnaam bestaat al. Kies een andere naam.')
            usb=uri.startswith('usb://')
            if usb:
                if uri not in usb_devices(): raise ValueError('USB-apparaat niet gevonden. Controleer de kabel en zoek opnieuw.')
            else:
                uri=network_uri(uri)
            if any(x.get('device-uri')==uri for x in current.values()):
                raise ValueError('Deze printer heeft al een wachtrij. Gebruik de bestaande printerkaart.')
            model=data['driver']
            if model=='everywhere':
                if usb: raise ValueError('Kies voor USB de driver van jouw model.')
            elif model not in drivers(): raise ValueError('Driver niet geïnstalleerd. Kies een model uit de lijst.')
            args+=['-E','-v',uri,'-m',model]
        elif name not in current: raise ValueError('Printer ontbreekt. Vernieuw de pagina.')
        elif op=='remove':
            if data.get('confirm')!=name: raise ValueError('Bevestig de exacte wachtrijnaam.')
            if c.getDefault()==name: raise ValueError('Kies eerst een andere systeemstandaard in CUPS met lpadmin -d NAAM.')
            jobs=c.getJobs(which_jobs='not-completed',requested_attributes=['job-id','job-printer-uri'])
            if any(not j.get('job-printer-uri') or unquote(j['job-printer-uri']).rstrip('/').split('/')[-1].casefold()==name.casefold() for j in jobs.values()):
                raise ValueError('CUPS heeft nog actieve opdrachten. Controleer de wachtrij.')
            args=['/usr/sbin/lpadmin','-x',name]
        elif op!='edit': raise ValueError('Onbekende actie')
        if op!='remove':
            args+=['-D',clean_label(data.get('label','')) or name,'-L',clean_label(data.get('location','')),
                   '-o','printer-is-shared='+('true' if data.get('shared') is True else 'false')]
        result=subprocess.run(args,capture_output=True,text=True,timeout=15)
        if result.returncode: raise ValueError((result.stderr or 'CUPS weigerde de wijziging')[:350])
        return True

if __name__=='__main__':
    a=sys.stdin.readline(8192).strip()
    if a.startswith('printer '):
        try: print(json.dumps({'result':manage(json.loads(a[8:]))}))
        except Exception as exc: print(json.dumps({'error':str(exc)[:400]}))
    if a.startswith('defaults '): defaults(a.split()[1:])
    if a=='check': run('/usr/sbin/cupsd','-t')
    if a=='fix': fix()
    if a=='enable': run('/usr/sbin/cupsenable','EPSON_XP-322_323_325_Series')
    if a=='avahi': run('/usr/bin/systemctl','restart','avahi-daemon.service')
    if a=='cups': run('/usr/bin/systemctl','restart','--no-block','cups.service')
    if a=='sleep-on': usb_sleep('auto')
    if a=='sleep-off': usb_sleep('on')
    if a=='logs':
        for name in ('error_log','access_log'):
            print(name)
            run('/usr/bin/tail','-n','60','/var/log/cups/'+name)
        run('/usr/bin/journalctl','-k','-n','40','--no-pager','--grep=usblp|usb 1-3:')
