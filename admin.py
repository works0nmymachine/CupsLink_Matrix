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
    return run(*cmd)
if __name__=='__main__':
    a=sys.stdin.readline(256).strip()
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
