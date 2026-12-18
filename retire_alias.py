"""One-time migration of the original Matrix class. Never delete a printer."""
import json
from pathlib import Path
import sqlite3
import sys

QUEUE='EPSON_XP-322_323_325_Series'
ALIAS='EPSON_XP-322_TheoMajoWifi'
LINKS=Path('/etc/cupslink/connections.json')
DB=Path('/var/lib/cupslink/jobs.db')

def retire(c,backup,links=LINKS,database=DB):
    if not links.exists(): return
    mapping=json.loads(links.read_text())
    if mapping.get(QUEUE)!=ALIAS: return
    if list(mapping.values()).count(ALIAS)!=1:
        raise ValueError('Meerdere koppelingen voor de Epson-groep. Controleer connections.json.')
    classes=c.getClasses()
    printers=c.getPrinters()
    if QUEUE not in printers or QUEUE in classes or not printers[QUEUE].get('device-uri','').startswith('usb://EPSON/'):
        raise ValueError('Geen bevestigde USB-wachtrij.')
    if ALIAS not in classes:
        print('Geen oude Epson-groep gevonden. Geen CUPS-bestemming gewijzigd.')
        return
    def verify():
        if c.getClasses().get(ALIAS)!=[QUEUE] or (c.getDefault() or '').casefold()==ALIAS.casefold():
            raise ValueError('De oude groep heeft andere leden of is de serverstandaard. Controleer lpstat -t.')
        from switch_port import on_printer
        jobs=c.getJobs(which_jobs='not-completed',requested_attributes=['job-id','job-printer-uri'])
        if any(not on_printer(j,QUEUE) for j in jobs.values()):
            raise ValueError('Controleer opdrachten voor de oude groep voordat je die verwijdert.')
    verify()
    attrs=c.getPrinterAttributes(uri='ipp://localhost/classes/'+ALIAS)
    if not attrs['printer-is-accepting-jobs'] or attrs['printer-state']!=3:
        raise ValueError('De oude groep is niet gereed. Controleer lpstat -t.')
    with sqlite3.connect(database) as db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute("SELECT 1 FROM jobs WHERE queue=? AND state NOT IN ('Voltooid','Verstuurd','Niet geprint','Geannuleerd','Mislukt')",(ALIAS,)).fetchone():
            raise ValueError('Rond eerst de CUPSLink-opdrachten voor de oude groep af.')
        (backup/'connections.json').write_bytes(links.read_bytes())
        (backup/'old-group.json').write_text(json.dumps({'shared':attrs['printer-is-shared']}))
        c.rejectJobs(ALIAS)
        try:
            verify()
            c.deleteClass(ALIAS)
        except Exception:
            if c.getClasses().get(ALIAS)==[QUEUE]: c.acceptJobs(ALIAS)
            raise
        if ALIAS in c.getClasses() or QUEUE not in c.getPrinters():
            raise ValueError('Verwijdering van de oude groep niet bevestigd.')
        db.execute("UPDATE settings SET v=? WHERE k='queue' AND v=?",(QUEUE,ALIAS))
        db.execute("INSERT OR REPLACE INTO settings(k,v) VALUES('former-queue',?)",(ALIAS,))
        mapping.pop(QUEUE)
        write_links(links,mapping)
    print('Oude netwerkgroep verwijderd · '+ALIAS+' · USB-wachtrij behouden.')

def write_links(links,mapping):
    tmp=links.with_suffix('.tmp')
    tmp.write_text(json.dumps(mapping))
    tmp.chmod(0o644)
    tmp.replace(links)

def restore(c,backup,links=LINKS):
    record=backup/'old-group.json'
    if not record.exists(): return
    attrs=json.loads(record.read_text())
    if ALIAS not in c.getClasses():
        if ALIAS in c.getPrinters() or QUEUE not in c.getPrinters():
            raise ValueError('Controleer de wachtrijen voordat je de groep herstelt.')
        c.addPrinterToClass(QUEUE,ALIAS)
    if c.getClasses().get(ALIAS)!=[QUEUE]: raise ValueError('De groep is gewijzigd.')
    c.setPrinterShared(ALIAS,attrs['shared'])
    c.enablePrinter(ALIAS)
    c.acceptJobs(ALIAS)
    mapping=json.loads(links.read_text()) if links.exists() else {}
    mapping[QUEUE]=ALIAS
    write_links(links,mapping)

if __name__=='__main__':
    import cups,fcntl
    with open('/run/cupslink-printer.lock','w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        {'retire':retire,'restore':restore}[sys.argv[1]](cups.Connection(host='/run/cups/cups.sock'),Path(sys.argv[2]))
