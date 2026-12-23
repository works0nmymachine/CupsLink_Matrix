import os, re, secrets, hashlib, subprocess, sqlite3, threading, time, shutil, tempfile, json
from pathlib import Path
from contextlib import contextmanager, closing
from fastapi import FastAPI, Request, HTTPException, Body
from fastapi.responses import FileResponse, Response
from PIL import Image, ImageOps
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4
import textwrap

os.umask(0o077)
root=Path(os.environ.get("STATE_DIRECTORY","data")).resolve()
root.mkdir(exist_ok=True)
epson='EPSON_XP-322_323_325_Series'
printer=os.getenv('QUEUE',epson)
demo=os.getenv("DEMO")=="1"
lock=threading.RLock()
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
sessions={}
tries={}
status={'port':8631,'network':os.getenv('PRINT_LAN',''),'interface':os.getenv('PRINT_INTERFACE','')}
remote=[]
@contextmanager
def db():
    with lock, closing(sqlite3.connect(root/'jobs.db')) as d, d:
        d.row_factory=sqlite3.Row
        yield d

with db() as d:
    d.executescript("""
    CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT,token TEXT UNIQUE,state TEXT,created INTEGER,updated INTEGER,options TEXT,cid INTEGER,pos INTEGER,detail TEXT,pages INTEGER);
    CREATE TABLE IF NOT EXISTS cups_archive(
        queue TEXT,cid INTEGER,created INTEGER,local_id INTEGER,payload TEXT,imported INTEGER,
        PRIMARY KEY(queue,cid,created));
    CREATE TABLE IF NOT EXISTS ipp_titles(
        queue TEXT,cid INTEGER,created INTEGER,title TEXT,priority INTEGER,
        PRIMARY KEY(queue,cid,created));
    CREATE TABLE IF NOT EXISTS ipp_sources(
        queue TEXT,cid INTEGER,created INTEGER,ip TEXT DEFAULT '',hostname TEXT DEFAULT '',
        custom_title TEXT DEFAULT '',custom_device TEXT DEFAULT '',
        PRIMARY KEY(queue,cid,created));
    CREATE TABLE IF NOT EXISTS events(ts INTEGER,msg TEXT);
    CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT);
    """)
    if 'queue' not in {r[1] for r in d.execute('PRAGMA table_info(jobs)')}:
        d.execute("ALTER TABLE jobs ADD COLUMN queue TEXT")
    d.execute("""UPDATE jobs SET queue=COALESCE(
        (SELECT a.queue FROM cups_archive a WHERE a.local_id=jobs.id LIMIT 1),
        (SELECT v FROM settings WHERE k='queue'),?) WHERE queue IS NULL""",(printer,))

def now(): return int(time.time())
def event(d,msg): d.execute("INSERT INTO events VALUES(?,?)",(now(),msg))
def get(d,k,default=''):
    r=d.execute("SELECT v FROM settings WHERE k=?",(k,)).fetchone()
    return r[0] if r else default
def put(d,k,v): d.execute('REPLACE INTO settings VALUES(?,?)',(k,v))
def digest(p,s): return hashlib.pbkdf2_hmac('sha256',p.encode(),s.encode(),600000).hex()
def password(p):
    if len(p)<12: raise ValueError("Minimaal 12 tekens")
    salt=secrets.token_hex(16)
    with db() as d: put(d,'pass',salt+digest(p,salt))
    sessions.clear()

def file(r): return root/(r['token']+'.pdf')
pending=('Wacht','Gepauzeerd')
live=('Overdracht','Bij CUPS','Controle')
done=('Voltooid','Verstuurd','Niet geprint','Geannuleerd','Mislukt')
def change(d,r,state,detail='',cid=None):
    if detail==state: detail=''
    if (r['state'],r['detail'],r['cid'])==(state,detail,cid): return
    d.execute("UPDATE jobs SET state=?,detail=?,cid=?,updated=? WHERE id=?",(state,detail,cid,now(),r['id']))
    event(d,f"#{r['id']} · {state}"+(f' · {detail}' if detail else ''))
def add(d,name,path,opt,pages,state='Concept',queue=None):
    token=secrets.token_hex(16)
    i=d.execute("INSERT INTO jobs(name,token,state,created,updated,options,pos,detail,pages,queue) VALUES(?,?,?,?,?,?,(select coalesce(max(pos),0)+1 from jobs),'',?,?)",(name,token,state,now(),now(),json.dumps(opt),pages,queue or printer)).lastrowid
    shutil.copyfile(path,root/(token+'.pdf'))
    event(d,f"#{i} · {state} · {name}")
    return i

def usb():
    for path in Path('/sys/bus/usb/devices').glob('*/idVendor'):
        try:
            if path.read_text().strip()=='04b8' and (path.parent/'idProduct').read_text().strip()=='08bf':
                return (path.parent/'power/control').read_text().strip()
        except OSError: continue
    return ''
def connection():
    import cups
    return cups.Connection(host='/run/cups/cups.sock')
colors={'Black':'Zwart','Photo Black':'Zwart','Cyan':'Blauw (cyaan)','Magenta':'Rood (magenta)','Yellow':'Geel'}
errors={'Ink out':'Een inktcartridge is leeg','Paper out':'Papier is op','Paper jam':'Papier is vastgelopen','Cover Open':'De klep staat open','Double feed':'Meerdere vellen tegelijk ingevoerd','Miscellaneous paper error':'Papierfout','Fatal Error':'Ernstige printerfout','Maintenance request':'Printer vraagt om onderhoud'}
def parse(text):
    state=re.search(r'^Status: (.+)$',text,re.M)
    if not state: return None
    error=re.search(r'^Error: (.+)$',text,re.M)
    ink={colors.get(k,k):int(v) for k,v in re.findall(r'^ +(\S.*?) {2,}(\d+)\s*$',text,re.M)}
    msg=''
    if error or state[1]=='Error':
        msg=errors.get(error[1].strip(),error[1].strip()) if error else 'Onbekende printerfout'
        empty=[k for k,v in ink.items() if v==0]
        if error and error[1]=='Ink out' and empty: msg='Vervang cartridge: '+', '.join(empty)
    # Epson can print in black for a limited time when only a colour is empty.
    black=bool(error and error[1]=='Ink out' and ink.get('Zwart',0)>0)
    return dict(state=state[1].strip(),error=msg,black=black,ink=ink,checked=now())
# IEEE 1284.4 (D4) Exit transaction: header for socket 0 plus command 0x08.
D4_EXIT=bytes([0,0,0,7,1,0,8])
def leave_d4(device):
    """escputil opens a D4 session but never exits it, which blocks the next status read and print data."""
    import select
    fd=os.open(device,os.O_RDWR|os.O_NONBLOCK)
    try:
        if not select.select([],[fd],[],2)[1]: return False
        os.write(fd,D4_EXIT)
        reply=b''
        while len(reply)<8 and select.select([fd],[],[],2)[0]:
            chunk=os.read(fd,64)
            if not chunk: break
            reply+=chunk
        return reply[:4]==bytes([0,0,0,8]) and reply[6:7]==b'\x88'
    except OSError: return False
    finally: os.close(fd)
def probe():
    # Only call while CUPS is idle: its USB backend needs the same interface.
    status.update(why='Geen Epson USB-printerpoort beschikbaar. Controleer de USB-verbinding.',timeout=False,usbLost=True)
    for node in Path('/sys/class/usbmisc').glob('lp*'):
        try:
            dev=(node/'device').resolve().parent
            if (dev/'idVendor').read_text().strip()!='04b8' or (dev/'idProduct').read_text().strip()!='08bf': continue
            device='/dev/usb/'+node.name
            if not Path(device).exists(): continue
            status['usbLost']=False
            if status.get('stale'):
                leave_d4(device)
                status['stale']=False
            p=subprocess.run(['/usr/bin/escputil','-q','-s','-u','-r',device],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env={'LC_ALL':'C'},timeout=15)
        except (OSError,subprocess.TimeoutExpired) as e:
            if isinstance(e,subprocess.TimeoutExpired):
                status.update(stale=True,timeout=True,why=quiet)
                try: status['stale']=not leave_d4(device)
                except OSError: pass
            else:
                status.update(why='USB uitlezen mislukt · '+str(e),timeout=False,usbLost=e.errno in (2,6,19))
            continue
        output=p.stdout.decode(errors='replace')
        errors_out=p.stderr.decode(errors='replace')
        if any(msg in errors_out+output for msg in ('No such device','No such file or directory','Device or resource busy')):
            status.update(usbLost=True,stale=False,why='USB-poort tijdelijk niet beschikbaar. Controleer de kabel en wacht tot de Epson klaar is.')
            continue
        found=parse(output)
        try: status['stale']=not leave_d4(device)
        except OSError: status['stale']=True
        if found: return found
        lines=p.stderr.decode(errors='replace').strip().splitlines()
        status['why']='Printer gaf geen status: '+(lines[-1][:200] if lines else 'geen uitvoer')
    return None
# The Epson stops answering after a few status reads, so read only when it matters.
WAKE=40   # seconds after power-on before the first read; earlier reads get "Unknown printer"
RETRY=60  # seconds between start-up attempts
TRIES=3   # start-up attempts per power-on
quiet='Geen antwoord binnen 15 seconden. Probeer opnieuw wanneer de Epson gereed is.'
def inspect(p,jobs,connected):
    """Read the printer once after it comes on and once after each CUPSLink job, never in a loop."""
    manual=bool(status.get('inkPending'))
    if manual and now()<status.get('retryAt',0): return None
    if not connected:
        status.update(ink=None,on=0,tries=0,blocked=False,stale=False,usbRetry=0,retryAt=0,inkPending=False,why='Geen USB-verbinding met de Epson.')
        return None
    if not status.get('on'): status.update(on=now(),tries=0,blocked=False,read=None,why='')
    if status.get('blocked') and not manual: return None
    if p.get('printer-state')!=3 or any(j.get('job-state') in (3,5) for j in jobs.values()): return None
    with db() as d: r=d.execute("SELECT id FROM jobs WHERE state='Bij CUPS' AND detail=? AND updated<=?",(checking,now()-10)).fetchone()
    job=r['id'] if r else None
    startup=not status.get('ink') and status.get('tries',0)<TRIES and now()-status['on']>=WAKE and now()-status.get('asked',0)>=RETRY
    if not (manual or startup or job and status.get('read')!=job): return None
    status.update(inkReading=True,inkPending=False,why='',timeout=False,usbLost=False,attempted=now())
    status['asked']=now()
    if job: status['read']=job
    else: status['tries']=status.get('tries',0)+1
    try:
        look=probe()
    except Exception as exc:
        status.update(why='Uitlezen mislukt · '+str(exc),stale=True)
        look=None
    finally:
        status['inkReading']=False
    if not look and status.get('usbLost') and not status.get('usbRetry'):
        status.update(usbRetry=1,retryAt=now()+8,inkPending=now(),why='USB-poort verdwenen. Opnieuw zoeken…')
        return None
    status.update(usbRetry=0,retryAt=0)
    if manual:
        with db() as d: event(d,'Epson · '+('Opnieuw uitgelezen' if look else status.get('why') or quiet))
    if job: status['result']=(job,look)
    if look:
        status.update(blocked=False,why='' if look.get('ink') else 'Status ontvangen zonder inktniveaus.',tries=0)
        status['ink']=status['last']=look
        with db() as d: put(d,'ink',json.dumps(look))
    elif manual or status.get('timeout') or not job and status['tries']>=TRIES:
        status.update(blocked=True,why=status.get('why') or quiet)
    return look
def stuck(p,jobs):
    # A printer in error can keep the USB backend waiting after its job has ended.
    if p.get('printer-state')!=4 or any(j.get('job-state')==5 for j in jobs.values()): status['since']=0
    elif not status.get('since'): status['since']=now()
    return bool(status['since']) and now()-status['since']>=60
def explain(result):
    unknown=re.search(r'Unknown directive (\S+) on line (\d+)',result)
    if unknown: return f'CUPS-configuratie: regel {unknown[2]} ({unknown[1]}) is ongeldig en wordt genegeerd. Printen blijft werken.'
    if 'cupsd.conf" is OK' in result: return 'CUPS-configuratie is in orde.'
    return 'CUPS-configuratie bevat een fout. Bekijk de technische details.'
checking='Verstuurd. Printer wordt gecontroleerd.'
def confirm(d,r,cid,look):
    # CUPS reports completed once the data is sent, even if nothing was printed.
    if r['detail']!=checking: return change(d,r,'Bij CUPS',checking,cid)
    if not look and status.get('result',(None,))[0]==r['id']: look=status['result'][1]
    age=now()-r['updated']
    if age<10: return
    if 'black-only' in json.loads(r['options']): change(d,r,'Verstuurd','In zwart-wit verstuurd met een lege kleur. Controleer de uitvoer.',cid)
    elif look and look['error']: change(d,r,'Niet geprint',look['error']+'. Kan na herstel alsnog uit de printer komen.',cid)
    elif look and look['state'] in ('Idle','Sleeping'): change(d,r,'Voltooid','',cid)
    elif age>(900 if look else 120): change(d,r,'Verstuurd','Printer gaf geen eindstatus. Controleer de uitvoer.',cid)
states={3:'Wacht',4:'Vastgehouden',5:'Verwerken',6:'Gestopt',7:'Geannuleerd',8:'Mislukt',9:'Voltooid'}
history_fields=['job-id','job-name','job-state','job-state-message','job-printer-uri',
                'time-at-creation','job-originating-user-name','job-originating-host-name',
                'job-impressions-completed','job-media-sheets-completed','job-k-octets']

def safe_title(value):
    if not isinstance(value,str): return ''
    name=value.replace('\\','/').rsplit('/',1)[-1].split('?',1)[0]
    name=re.sub(r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]',' ',name)
    name=' '.join(name.split())[:255]
    if name.casefold() in ('','unknown','untitled','privé','private','(null)','.','..'): return ''
    return '' if re.fullmatch('CL-[0-9a-f]{32}',name) else name

# Resolve the socket peer off the print path. Never trust a forwarded header.
lookups=threading.BoundedSemaphore(4)

def resolve_peer(key,ip):
    try:
        result=subprocess.run(['getent','hosts',ip],capture_output=True,timeout=3,check=True)
        host=result.stdout.decode('utf-8','replace').split()[1].rstrip('.')
        if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9._-]{0,252}',host): return
        with db() as d:
            d.execute('UPDATE ipp_sources SET hostname=? WHERE queue=? AND cid=? AND created=? AND ip=?',
                      (host,*key,ip))
    except (OSError,IndexError,subprocess.SubprocessError,sqlite3.Error):
        pass
    finally:
        lookups.release()

def record_title(queue,cid,created,document,job,ip=''):
    doc=safe_title(document)
    title=doc or safe_title(job)
    key=(queue,cid,created)
    with db() as d:
        if ip:
            added=d.execute("""INSERT OR IGNORE INTO ipp_sources(queue,cid,created,ip)
                               VALUES(?,?,?,?)""",(*key,ip)).rowcount
        if title:
            d.execute("""INSERT INTO ipp_titles VALUES(?,?,?,?,?)
            ON CONFLICT(queue,cid,created) DO UPDATE SET title=excluded.title,priority=excluded.priority
            WHERE excluded.priority>ipp_titles.priority""",(queue,cid,created,title,2 if doc else 1))

    if ip and added and lookups.acquire(blocking=False):
        try: threading.Thread(target=resolve_peer,args=(key,ip),daemon=True).start()
        except RuntimeError: lookups.release()

def admin_network_log(d,history,live,events):
    # The local scheduler assigns IDs and creation times during submission.
    # Do not attach stale names after a spool reset or to another queue.
    names={}
    sources={}
    logged={}
    for r in d.execute('SELECT * FROM ipp_sources'):
        sources.setdefault((r['queue'],r['cid']),[]).append(r)
    for r in d.execute('SELECT * FROM ipp_titles ORDER BY created DESC'):
        names.setdefault((r['queue'],r['cid']),[]).append(r)
        logged[r['queue'],r['cid'],r['created']]=[r['title']]
    for entries in sources.values():
        for r in entries:
            if r['ip']:
                logged.setdefault((r['queue'],r['cid'],r['created']),['Documentnaam onbekend']).extend(
                    [r['hostname'],r['ip']])
    for (_,cid,ts),parts in logged.items():
        if ts>=now()-2592000:
            events.append(dict(ts=ts,msg=f"IPP · CUPS #{cid} · "+' · '.join(filter(None,parts))))
    events.sort(key=lambda e:e['ts'],reverse=True)
    del events[300:]
    for item in history+live:
        if item.get('source')=='CUPSLink': continue
        hits=names.get((item['queue'],item['id']),[])
        match=next((x for x in hits if abs(x['created']-item['created'])<=30),None)
        item['name']=match['title'] if match else safe_title(item['name']) or 'Privé'
        entries=sources.get((item['queue'],item['id']),[])
        source=next((x for x in entries if x['ip'] and abs(x['created']-item['created'])<=30),None)
        custom=next((x for x in entries if x['created']==item['created']),None)
        if source:
            item.update(ip=source['ip'],device=source['hostname'])
        if custom:
            item.update(customTitle=custom['custom_title'],customDevice=custom['custom_device'])
            if custom['custom_title']: item['name']=custom['custom_title']
            if custom['custom_device']: item['device']=custom['custom_device']
        item['missingTitle']=item['name']=='Privé'

def job_queue(j):
    from urllib.parse import urlsplit, unquote
    path=unquote(urlsplit(str(j.get('job-printer-uri') or '')).path)
    name=path.rstrip('/').rsplit('/',1)[-1]
    for x in status.get('printers',[]):
        if x.get('aliasActive') and x['alias'].casefold()==name.casefold(): return x['name']
    return name

def queue_matches(j,target=None):
    return job_queue(j).casefold()==(target or printer).casefold()

def read_jobs(c,which='all'):
    # pycups only includes entries with an explicit job-id in the IPP reply.
    return c.getJobs(which_jobs=which,requested_attributes=history_fields)

def migration_jobs(c,expected):
    jobs=read_jobs(c,'completed')
    def usable(j):
        return j.get('job-state') in (7,8,9) and queue_matches(j)
    ready={cid:j for cid,j in jobs.items() if cid in expected and usable(j)}
    print('CUPS-lijst:',len(jobs),'| passend bij de printer:',len(ready))
    errors=[]
    for cid in sorted(expected-ready.keys()):
        try:
            j=c.getJobAttributes(cid)
            if j.get('job-id',cid)!=cid or not usable(j):
                errors.append((cid,'status of printer wijkt af'))
                continue
            ready[cid]=j
        except Exception as exc:
            errors.append((cid,str(exc)))
    if errors:
        raise SystemExit(f'Import gestopt. {len(errors)} ontbrekende opdrachten. Eerste meldingen: {errors[:5]}')
    return ready

def archive_jobs(jobs,queues=None):
    """Snapshot terminal IPP records. This table is never read by the dispatcher."""
    with db() as d:
        known={q.casefold():q for q in (queues or [printer])}
        local=list(d.execute("SELECT id,token,name,cid,created,queue FROM jobs"))
        tickets={'CL-'+r['token']:r for r in local}
        ids={r['cid']:r for r in local if r['cid']}
        records=[]
        for cid,j in jobs.items():
            state=j.get('job-state')
            queue=known.get(job_queue(j).casefold())
            if state not in (7,8,9) or not queue:
                continue
            created=int(j.get('time-at-creation') or 0)
            title=j.get('job-name') or ''
            match=tickets.get(title)
            if match is None and not title and cid in ids and created>=ids[cid]['created']-60:
                match=ids[cid]
            if match and match['queue']!=queue: match=None
            source='CUPSLink' if match or re.fullmatch('CL-[0-9a-f]{32}',title) else 'CUPS'
            name=match['name'] if match else ('Document' if source=='CUPSLink' else title or 'Privé')
            meta=dict(name=name,state=states[state],source=source,
                      user=j.get('job-originating-user-name') or '',
                      host=j.get('job-originating-host-name') or '',
                      pages=j.get('job-impressions-completed'),sheets=j.get('job-media-sheets-completed'),
                      kib=j.get('job-k-octets'),detail=j.get('job-state-message') or '')
            records.append((queue,cid,created,match['id'] if match else None,json.dumps(meta),now()))
        d.executemany("""INSERT INTO cups_archive VALUES(?,?,?,?,?,?)
            ON CONFLICT(queue,cid,created) DO UPDATE SET
            local_id=excluded.local_id, payload=excluded.payload
            WHERE cups_archive.local_id IS NULL AND excluded.local_id IS NOT NULL""",records)
        return len(records)

def archived(d):
    rows=d.execute("""SELECT a.* FROM cups_archive a LEFT JOIN jobs j ON j.id=a.local_id
                      WHERE j.id IS NULL ORDER BY a.created DESC""")
    return [dict(id=r['cid'],queue=r['queue'],created=r['created'],**json.loads(r['payload'])) for r in rows]

def update_remote(jobs):
    global remote
    remote=[dict(id=k,queue=job_queue(v),name=v.get('job-name') or 'Privé',
                 state=states.get(v.get('job-state'),'Onbekend'),created=v.get('time-at-creation',0),
                 detail=v.get('job-state-message') or '')
            for k,v in sorted(jobs.items(),reverse=True) if v.get('job-state') not in (7,8,9)
            and job_queue(v) and not re.fullmatch('CL-[0-9a-f]{32}',str(v.get('job-name','')))][:200]

def cycle(c,p,jobs,connected,look=None,target=None):
    target=target or printer
    with db() as d:
        r=d.execute("SELECT * FROM jobs WHERE queue=? AND state IN ('Overdracht','Bij CUPS','Controle') ORDER BY id LIMIT 1",(target,)).fetchone()
        if r:
            title='CL-'+r['token']
            cid=r['cid'] or next((k for k,j in jobs.items() if j.get('job-name')==title),None)
            j=jobs.get(cid)
            if not j and cid:
                try: j=c.getJobAttributes(cid)
                except Exception:
                    change(d,r,'Controle','CUPS kan de opdracht niet meer vinden',cid)
                    return
            if not j or j.get('job-name',title)!=title:
                change(d,r,'Controle','Overdracht onzeker. Controleer de uitvoer.',cid)
                return
            state=j.get('job-state')
            if state==9 and target!=epson: return change(d,r,'Voltooid','Volgens CUPS',cid)
            if state==9: return confirm(d,r,cid,look)
            msg=str(j.get('job-state-message') or states.get(state,''))
            if state not in (7,8,9) and now()-r['updated']>900: msg+=' · Controleer voortgang'
            elif state not in (7,8,9) and r['detail']==msg+' · Controleer voortgang': msg=r['detail']
            change(d,r,states[state] if state in (7,8,9) else 'Bij CUPS',msg,cid)
            return
        if shutil.disk_usage(root).free<128*1024**2: return
        if not connected or not p.get('printer-is-accepting-jobs') or p.get('printer-state')!=3 or get(d,'pause')=='1': return
        ink=(status.get('ink') or {}) if target==epson else {}
        if ink.get('error') and not ink.get('black'): return
        # During a colour error only jobs the user explicitly switched to black may pass.
        r=next((r for r in d.execute("SELECT * FROM jobs WHERE queue=? AND state='Wacht' ORDER BY pos",(target,)) if not ink.get('error') or 'black-only' in json.loads(r['options'])),None)
        if not r: return
        change(d,r,'Overdracht')
    # Commit the unique ticket before crossing the process boundary.
    try:
        cid=c.printFile(target,str(file(r)),'CL-'+r['token'],{k:v for k,v in json.loads(r['options']).items() if k!='black-only'})
    except Exception as e:
        with db() as d: change(d,r,'Controle',str(e))
    else:
        with db() as d: change(d,r,'Bij CUPS','Ontvangen',cid)

def clean():
    with db() as d:
        for r in d.execute("SELECT * FROM jobs WHERE state IN ('Concept','Voltooid','Verstuurd','Niet geprint','Geannuleerd','Mislukt')"):
            age=now()-r['updated']
            if age>={'Concept':86400,'Geannuleerd':0,'Voltooid':86400*int(get(d,'days','7')),'Verstuurd':2592000,'Niet geprint':2592000,'Mislukt':2592000}[r['state']]:
                file(r).unlink(missing_ok=True)
                if r['state']=='Concept' or age>31536000: d.execute("DELETE FROM jobs WHERE id=?",(r['id'],))
        d.execute("DELETE FROM ipp_sources WHERE created<?",(now()-31536000,))
        d.execute("DELETE FROM ipp_titles WHERE created<?",(now()-31536000,))
        d.execute("DELETE FROM events WHERE ts<?",(now()-2592000,))
        tokens={r[0] for r in d.execute('SELECT token FROM jobs')}
        for path in root.glob('*.pdf'):
            if path.stem not in tokens: path.unlink(missing_ok=True)

queue_lock=threading.RLock()

def poll_queue(c,names,previous=None):
    # Manual and background reads must not publish snapshots out of order.
    with queue_lock:
        jobs=read_jobs(c)
        update_remote(jobs)
        terminal={k for k,j in jobs.items() if j.get('job-state') in (7,8,9)}
        if terminal!=previous:
            try:
                status['archiveCount']=archive_jobs(jobs,names)
                status['archiveError']=''
            except Exception as exc:
                status['archiveError']=str(exc)
                terminal=None
        return jobs,terminal

def queue_action(data):
    cancel=data['a']=='cancel-network'
    if demo:
        if cancel: raise HTTPException(409,'Annuleren is uitgeschakeld in de demo.')
        return {'refreshed':True}
    with queue_lock:
        names={p['name'] for p in status.get('printers',[])}
        if cancel:
            cid,created,q=data.get('id'),data.get('created'),data.get('queue')
            if type(cid) is not int or type(created) is not int or not isinstance(q,str) or cid<=0 or created<=0:
                raise HTTPException(400,'Ongeldige opdracht.')
            if q not in names or not any(r['id']==cid and r['created']==created and r['queue']==q for r in remote):
                raise HTTPException(409,'Opdracht niet meer actief. Ververs de wachtrij.')
            with db() as d:
                if d.execute("SELECT 1 FROM jobs WHERE cid=? AND state IN ('Bij CUPS','Overdracht','Controle')",(cid,)).fetchone():
                    raise HTTPException(409,'Gebruik de knop bij de CUPSLink-opdracht.')
            printer_command(dict(op='cancel-network',name=q,id=cid,created=created))
            with db() as d: event(d,f'Annulering aangevraagd · CUPS #{cid} · {q}')
        try:
            jobs,_=poll_queue(connection(),names)
        except Exception as exc:
            if cancel: return {'refreshed':False,'cancelled':False}
            raise HTTPException(503,'CUPS reageert niet. De vorige lijst blijft zichtbaar.') from exc
        return dict(refreshed=True,cancelled=cancel and jobs.get(cid,{}).get('job-state')==7)

def worker():
    global printer
    previous=None
    archived_ids=None
    with db() as d:
        status['last']=json.loads(get(d,'ink') or 'null')
        printer=get(d,'queue') or printer
    n=0
    while True:
        try:
            if n%60==0: clean()
            n+=1
            power=usb()
            status.update(usb=power,space=shutil.disk_usage(root).free//1048576,checked=now())
            if n%10==1:
                status['avahi']=subprocess.run(['systemctl','is-active','--quiet','avahi-daemon'],timeout=3,stderr=subprocess.DEVNULL).returncode==0
                try: status['config']='Ongeldige regel in de CUPS-configuratie' if re.search(r'(?m)^JobPrivateValues\s+none\s*$',Path('/etc/cups/cupsd.conf').read_text()) else ''
                except OSError: status['config']='Configuratie niet leesbaar'
            c=connection()
            status['printers']=printers(c)
            try: status['serverDefault']=c.getDefault()
            except Exception: status.pop('serverDefault',None)
            names={x['name'] for x in status['printers']}
            # Keep processing legacy local jobs addressed to an existing class.
            aliases={x['alias']:x['name'] for x in status['printers'] if x.get('aliasActive')}
            with lock:
                if printer in aliases: printer=aliases[printer]
            jobs,archived_ids=poll_queue(c,names,None if n%6==1 else archived_ids)
            with db() as d:
                targets={r[0] for r in d.execute("SELECT DISTINCT queue FROM jobs WHERE state IN ('Wacht','Bij CUPS','Controle','Overdracht')")}
            targets.update([printer,epson])
            if status.get('inkPending') and now()-status['inkPending']>120:
                status.update(inkPending=False,why='Printer bleef bezet. Probeer het later opnieuw.')
            status.update(cups=True,ready=False,device='Niet beschikbaar',error='',info='',reason=[],stuck=False)
            for target in sorted(targets):
                try:
                    present=target in names or target in aliases
                    p=c.getPrinterAttributes(target) if present else {}
                    subset={k:j for k,j in jobs.items() if queue_matches(j,target)}
                    if target==printer and present:
                        status.update(ready=p.get('printer-is-accepting-jobs'),device={3:'Gereed',4:'Bezig',5:'Gestopt'}.get(p.get('printer-state'),'Onbekend'),info='' if 'exited with no errors' in p.get('printer-state-message','') else p.get('printer-state-message',''),reason=p.get('printer-state-reasons',[]),stuck=stuck(p,subset))
                    look=inspect(p,subset,power) if target==epson and present else None
                    cycle(c,p,jobs,present and (target!=epson or power),look,target)
                except Exception as exc:
                    status['error']=f'{target}: {exc}'
        except Exception as e:
            status.update(cups=False,error=str(e),device='Onbekend',ready=False,stuck=False,since=0)
        key=(status.get('cups'),status.get('usb'),status.get('device'),status.get('error'),status.get('avahi'),(status.get('ink') or {}).get('error'))
        if previous!=key:
            with db() as d: event(d,('USB verbonden' if key[1] else 'USB afwezig')+' · '+str(key[2])+' '+str(key[3] or '')+' · Avahi '+('actief' if key[4] else 'inactief')+(' · '+key[5] if key[5] else ''))
            previous=key
        time.sleep(5)

def printers(c):
    from admin import aliases
    links=aliases()
    classes=c.getClasses() if links else {}
    queues=c.getPrinters()
    # pycups can include CUPS classes in getPrinters. Collapse only our verified aliases.
    managed={alias for name,alias in links.items() if name in queues and classes.get(alias)==[name]}
    return [dict(name=k,printerType=v.get('printer-type',0),alias=links.get(k,''),aliasActive=bool(k in links and classes.get(links[k])==[k]),location=v.get('printer-location',''),info=v.get('printer-info',''),model=v.get('printer-make-and-model',''),uri=v.get('device-uri','').split('?')[0],state={3:'Gereed',4:'Bezig',5:'Gestopt'}.get(v.get('printer-state'),'Onbekend'),shared=bool(v.get('printer-is-shared'))) for k,v in sorted(queues.items()) if k not in managed]

@app.on_event("startup")
def start():
    if demo: status.update(printers=[dict(name=printer,info='EPSON XP-322',model='Epson XP-320 Series - epson-inkjet-printer-escpr',uri='usb://EPSON/XP-322%20323%20325%20Series',state='Gereed',shared=True)],usb='',cups=True,device='Gereed',ready=True,space=8192,avahi=True,config='',info='',reason=[])
    else: threading.Thread(target=worker,daemon=True).start()

@app.middleware('http')
async def guard(req:Request,call_next):
    if req.method=='POST':
        if req.headers.get('x-cupslink')!='1' or req.headers.get('origin',str(req.base_url).rstrip('/'))!=str(req.base_url).rstrip('/'): return Response(status_code=403)
        if not req.headers.get('content-length','').isdigit() or int(req.headers['content-length'])>52*1024**2: return Response(status_code=413)
    token=req.cookies.get('cl','')
    req.state.admin=sessions.get(token,0)>now()
    with db() as d: guest=get(d,'guest')=='1'
    if req.url.path not in ('/','/login') and not (req.state.admin or guest): return Response(status_code=401)
    res=await call_next(req)
    res.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Content-Security-Policy':"frame-ancestors 'self'; base-uri 'none'; form-action 'self'"})
    return res
@app.get('/')
def home(): return FileResponse(Path(__file__).with_name('index.html'))

@app.post('/login')
def login(req:Request,data:dict):
    ip=req.client.host
    tries[ip]=[t for t in tries.get(ip,[]) if t>now()-300]
    if len(tries[ip])>=6: raise HTTPException(429,'Probeer over vijf minuten opnieuw')
    tries[ip].append(now())
    with db() as d: h=get(d,'pass')
    if not h or not secrets.compare_digest(h[32:],digest(str(data.get('password','')),h[:32])): raise HTTPException(403,'Onjuist CUPSLink-wachtwoord')
    tries.pop(ip,None)
    t=secrets.token_urlsafe(32)
    sessions[t]=now()+43200
    res=Response('true')
    res.set_cookie('cl',t,httponly=True,samesite='strict',secure=req.url.scheme=='https')
    return res
@app.post('/logout')
def logout(req:Request):
    sessions.pop(req.cookies.get('cl'),None)
    return True

@app.get('/state')
def read(req:Request):
    with db() as d:
        rows=[{**dict(r),'available':file(r).exists()} for r in d.execute("SELECT * FROM jobs ORDER BY pos")]
        history=archived(d) if req.state.admin else []
        events=[dict(r) for r in d.execute('SELECT * FROM events ORDER BY rowid DESC LIMIT 300')]
        if req.state.admin:
            live=[dict(j) for j in remote]
            admin_network_log(d,history,live,events)
        else:
            live=[{**j,'name':'Privé','detail':''} for j in remote]
        former=get(d,'former-queue')
        if former and not any(x['name']==former for x in status.get('printers',[])):
            for r in rows:
                if r['queue']==former: r['queue']=epson
            for r in history:
                if r['queue']==former: r['queue']=epson
        view=status.copy()
        view['printers']=[]
        for x in status.get('printers',[]):
            view['printers'].append(dict(x,info=x.get('info') or x['name']))
        return dict(address=os.getenv('ADDRESS',''),epson=epson,archive=history,admin=req.state.admin,guest=get(d,'guest')=='1',days=get(d,'days','7'),defaults=json.loads(get(d,'defaults') or json.dumps(defaults)),pause=get(d,'pause')=='1',jobs=rows,events=events,status=view,remote=live,printer=printer,demo=demo)

@app.get('/pdf/{i}')
def pdf(i:int):
    with db() as d:
        r=d.execute('SELECT * FROM jobs WHERE id=?',(i,)).fetchone()
        if not r or not file(r).exists(): raise HTTPException(404)
        return FileResponse(file(r),media_type='application/pdf')

def convert(src,ext):
    out=src.with_suffix('.pdf')
    if ext=='.pdf': pass
    elif ext in ('.png','.jpg','.jpeg','.webp'):
        with Image.open(src,formats=['JPEG','PNG','WEBP']) as im:
            if im.width*im.height>32000000: raise ValueError()
            im=ImageOps.exif_transpose(im).convert('RGBA')
            bg=Image.new('RGB',im.size,'white')
            bg.paste(im,mask=im.getchannel('A'))
            bg.save(out,resolution=150)
    elif ext=='.txt':
        if src.stat().st_size>500000: raise ValueError()
        c=Canvas(str(out),pagesize=A4)
        y=800
        for line in src.read_text('utf-8-sig').splitlines() or ['']:
            for part in textwrap.wrap(line,85) or ['']:
                if y<40: c.showPage(); y=800
                c.setFont('Courier',10)
                c.drawString(40,y,part)
                y-=14
        c.save()
    elif ext in ('.docx','.xlsx','.pptx','.odt','.ods','.odp'):
        # Run office in an isolated filesystem without network or app data.
        subprocess.run(['bwrap','--unshare-all','--die-with-parent','--ro-bind','/usr','/usr','--symlink','usr/lib','/lib','--symlink','usr/lib64','/lib64','--symlink','usr/bin','/bin','--ro-bind','/etc/fonts','/etc/fonts','--ro-bind','/etc/libreoffice','/etc/libreoffice','--ro-bind','/etc/alternatives','/etc/alternatives','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--bind',str(src.parent),'/work','--chdir','/work','--setenv','HOME','/tmp','/usr/bin/libreoffice','--headless','--convert-to','pdf',src.name],timeout=55,check=True)
    else: raise ValueError()
    info=subprocess.check_output(['/usr/bin/pdfinfo',str(out)],env={'LC_ALL':'C'},timeout=12,stderr=subprocess.DEVNULL).decode(errors='replace')
    if re.search('Encrypted:\\s+yes',info): raise ValueError()
    return out,int(re.search(r'Pages:\s+(\d+)',info)[1])

@app.post('/upload')
def upload(req:Request,body:bytes=Body(...)):
    from urllib.parse import unquote
    name=Path(unquote(req.headers.get('x-name',''))).name[:180]
    if not body or len(body)>50*1024**2 or shutil.disk_usage(root).free<512*1024**2: raise HTTPException(400,'Controleer bestandsgrootte en vrije ruimte')
    with tempfile.TemporaryDirectory() as tmp:
        ext=Path(name).suffix.lower()
        src=Path(tmp)/('document'+ext)
        src.write_bytes(body)
        try: path,pages=convert(src,ext)
        except Exception: raise HTTPException(400,'Conversie mislukt. Probeer een onbeveiligde PDF.')
        with db() as d: return add(d,name,path,{},pages)

# Option names and values come from the Epson ESC/P-R driver (PPD).
sizes=['A4','TA4','A5','A6','B5','Letter','TLetter','Legal','4X6FULL','T4X6FULL','2L','T2L','L','TL','INDEX5','8x10','T8x10','4X7','T4X7','ENV10','ENVC6']
borderless=[s for s in sizes if s[0]=='T']
papers=['PLAIN_NORMAL','PLAIN_HIGH','PMMATT_NORMAL','PMMATT_HIGH','PLATINA_NORMAL','PLATINA_HIGH','PMPHOTO_DRAFT','PMPHOTO_NORMAL','PMPHOTO_HIGH','PSGLOS_DRAFT','PSGLOS_NORMAL','PSGLOS_HIGH','ENV_NORMAL','ENV_HIGH']
defaults={'PageSize':'A4','MediaType':'PLAIN_NORMAL','Ink':'COLOR','fit-to-page':'true'}
def validate(opts,pages):
    if not isinstance(opts,dict): raise HTTPException(400,"Ongeldige opties")
    choices={'PageSize':sizes,'MediaType':papers,'Ink':['COLOR','MONO'],'orientation-requested':['3','4'],'number-up':['1','2','4','6','9','16'],'copies':list(map(str,range(1,51))),'fit-to-page':['true'],'sides':['one-sided','two-sided-long-edge','two-sided-short-edge']}
    for k,v in opts.items():
        if k=='page-ranges' and isinstance(v,str) and re.fullmatch(r'\d{1,5}(-\d{1,5})?(,\d{1,5}(-\d{1,5})?)*',str(v)) and len(v)<120:
            for a in v.split(','):
                ns=list(map(int,a.split('-')))
                if not 1<=ns[0]<=ns[-1]<=pages: raise HTTPException(400,'Paginanummer buiten bereik')
        elif v not in choices.get(k,[]): raise HTTPException(400,'Controleer '+k)
    if opts.get('PageSize') in borderless and str(opts.get('MediaType','PLAIN')).startswith(('PLAIN','ENV')): raise HTTPException(400,'Randloos kan alleen op fotopapier of mat papier')
    return opts

def helper(action):
    import socket
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(37 if action.startswith('printer ') else 12)
            s.connect('/run/cupslink-admin.sock')
            s.sendall(action.encode()+b'\n')
            return s.makefile().read()
    except OSError: raise HTTPException(503,'Lokale beheerfunctie niet beschikbaar')

def printer_command(data):
    raw=helper('printer '+json.dumps(data,ensure_ascii=True))
    try: result=json.loads(raw)
    except ValueError: raise HTTPException(503,'Geen antwoord van de beheerfunctie. Controleer cupslink-admin.socket en de versie van admin.py.')
    if 'error' in result: raise HTTPException(409,result['error'])
    return result['result']

def local_announcements(name):
    from urllib.parse import urlsplit,unquote
    try:
        p=subprocess.run(['/usr/bin/ippfind','-T','3','_ipp._tcp','_ipps._tcp','--local','--print-name','--print'],
                         capture_output=True,timeout=7,text=True,errors='replace')
        if p.returncode not in (0,1): return None
        found=[]
        lines=p.stdout.splitlines()
        for i,uri in enumerate(lines):
            if not uri.startswith(('ipp://','ipps://')): continue
            if urlsplit(uri).port==8631 and unquote(urlsplit(uri).path).rstrip('/')=='/printers/'+name:
                found.append(dict(uri=uri,label=lines[i-1] if i and '://' not in lines[i-1] else ''))
        return found
    except (OSError,ValueError,subprocess.TimeoutExpired):
        return None

def discover():
    found=[]
    warnings=[]
    try: found.extend(printer_command({'op':'usb'}))
    except HTTPException as e: warnings.append(e.detail)
    try:
        p=subprocess.run(['/usr/bin/ippfind','-T','4','_ipp._tcp','_ipps._tcp','--print'],capture_output=True,timeout=8,text=True)
        if p.returncode>1: warnings.append('Netwerkdetectie mislukt. Controleer Avahi via Diagnose.')
        for uri in p.stdout.splitlines()[:60]:
            if uri.startswith(('ipp://','ipps://')) and '/printers/' not in uri:
                found.append(uri.strip())
    except (OSError,subprocess.TimeoutExpired): warnings.append('Controleer of cups-ipp-utils is geïnstalleerd.')
    return dict(devices=sorted(set(found)),warnings=warnings)

def verify_printer(uri):
    from admin import network_uri
    if uri.startswith('usb://'):
        if uri not in printer_command({'op':'usb'}):
            raise HTTPException(409,'USB-printer ontbreekt. Zet de printer aan en kies Opnieuw zoeken.')
        return uri
    try:
        uri=network_uri(uri)
        p=subprocess.run(['/usr/bin/ipptool','-T','5','-t',uri,'/usr/share/cups/ipptool/get-printer-attributes.test'],
                         capture_output=True,timeout=10)
        if p.returncode: raise HTTPException(409,'Geen geldige IPP-reactie. Controleer het adres, het printerpad en of IPP aanstaat.')
    except ValueError as exc: raise HTTPException(400,str(exc))
    except FileNotFoundError: raise HTTPException(503,'Installeer cups-ipp-utils op de server.')
    except (OSError,subprocess.TimeoutExpired): raise HTTPException(409,'Printer reageert niet. Controleer de verbinding en probeer opnieuw.')
    return uri

printer_lock=threading.Lock()

def verify_printer_settings(name,data):
    try:
        items=printers(connection())
    except Exception as exc:
        raise HTTPException(503,'CUPS kon na opslaan niet worden uitgelezen. Controleer de printerkaart.') from exc
    status['printers']=items
    row=next((x for x in items if x['name']==name),None)
    if not row: raise HTTPException(409,'CUPS meldt deze printer niet meer.')
    expected={'info':data.get('label','').strip() or name}
    if data['op']!='names':
        expected.update(location=data.get('location','').strip(),shared=data.get('shared') is True)
    labels={'info':'printernaam','location':'locatie','shared':'delen'}
    diff=[labels[k] for k,v in expected.items() if row[k]!=v]
    if diff: raise HTTPException(409,'CUPS bevestigt deze instellingen niet · '+', '.join(diff))

def choose_default(d,name):
    global printer
    if not demo: printer_command({'op':'default','name':name})
    put(d,'queue',name)
    printer=status['serverDefault']=name
    event(d,'Standaardprinter voor CUPSLink en CUPS · '+name)


@app.post('/printers')
def printer_admin(req:Request,data:dict):
    global printer
    if not req.state.admin: raise HTTPException(403,'Log in als beheerder.')
    if demo: raise HTTPException(409,'Printerbeheer is uitgeschakeld in de demo.')
    op=data.get('op')
    if op=='discover': return discover()
    if op=='drivers': return printer_command({'op':'drivers'})
    if op not in ('verify','add','edit','remove','names','broadcast-info','broadcast-set','broadcast-start'): raise HTTPException(400,'Onbekende actie')
    if op in ('verify','add'):
        data['uri']=verify_printer(str(data.get('uri','')))
        if op=='verify': return {'uri':data['uri']}
    name=data.get('name')
    if not isinstance(name,str) or not name: raise HTTPException(400,'Vul de wachtrijnaam in.')
    if op=='names':
        from admin import clean_label
        try:
            label=clean_label(data.get('label'))
        except ValueError as exc: raise HTTPException(400,str(exc))
        if not label or any(k in data for k in ('local','linked','alias')):
            raise HTTPException(400,'Gebruik één printernaam. Vernieuw de pagina.')
        data={'op':'names','name':name,'label':label}
        with printer_lock:
            printer_command(data)
            verify_printer_settings(name,data)
            with db() as d:
                event(d,'Printernaam bevestigd door CUPS · '+label)
        return True
    if op=='broadcast-info':
        from ipp_bridge import recent
        info=printer_command({'op':op,'name':name})
        with db() as d: info['enabled']=get(d,'announce',os.getenv('PRINT_ANNOUNCE','1'))=='1'
        info['attempts']=[r for r in list(recent) if now()-r['ts']<=600][:8]
        info['protocols']='IPP en IPPS · 8631'
        info['browsing']=info['enabled']
        info['queues']=[x['name'] for x in status.get('printers',[]) if x.get('shared')]
        status['avahi']=info['active']
        info['announcements']=local_announcements(name) if info['active'] else None
        return info
    if op in ('broadcast-set','broadcast-start'):
        with printer_lock:
            if op=='broadcast-start': printer_command({'op':op,'name':name})
            else:
                if type(data.get('enabled')) is not bool: raise HTTPException(400,'Kies aan of uit.')
                with db() as d: put(d,'announce','1' if data['enabled'] else '0')
            message='Avahi ingeschakeld' if op=='broadcast-start' else 'DNS-SD voor gedeelde printers '+('aan' if data['enabled'] else 'uit')
            with db() as d: event(d,message)
        return True
    with printer_lock:
        if op=='remove':
            with db() as d:
                if name==printer: raise HTTPException(409,'Kies eerst een andere standaardprinter met de ster.')
                if d.execute("SELECT 1 FROM jobs WHERE queue=? AND state NOT IN ('Voltooid','Verstuurd','Niet geprint','Geannuleerd','Mislukt')",(name,)).fetchone():
                    raise HTTPException(409,'Er zijn nog concepten of opdrachten. Kies daarvoor eerst een andere printer.')
                printer_command(data)
                d.execute('DELETE FROM settings WHERE k=?',('local-name:'+name,))
                status['printers']=[x for x in status.get('printers',[]) if x['name']!=name]
        else:
            printer_command(data)
            verify_printer_settings(name,data)
        with db() as d:
            if op in ('edit','add') and data.get('standard') is True:
                choose_default(d,name)
            event(d,{'add':'Printer toegevoegd','edit':'Printer gewijzigd','remove':'Printer verwijderd'}[op]+' · '+name)
    return True

def set_job_options(d,r,data):
    target=data.get('queue',r['queue'])
    if target not in {printer,r['queue'],*[x['name'] for x in status.get('printers',[])]}:
        raise HTTPException(400,'Onbekende printer')
    opts=validate(data['opts'],r['pages'])
    if target!=epson:
        for key in ('Ink','MediaType','PageSize','black-only'):
            opts.pop(key,None)
    d.execute("UPDATE jobs SET options=?,queue=? WHERE id=?",(json.dumps(opts),target,r['id']))

@app.post('/action')
def act(req:Request,data:dict):
    a=data.get('a')
    if a not in ('queue-refresh','batch','send','edit','copy','hold','resume','up','down','cancel','failed','black') and not req.state.admin: raise HTTPException(403,'Log in als beheerder')
    if a=='queue-refresh' or a=='cancel-network': return queue_action(data)
    if a=='network-label':
        cid,created,q=data.get('id'),data.get('created'),data.get('queue')
        if type(cid)!=int or type(created)!=int or not isinstance(q,str) or created<=0:
            raise HTTPException(400,'Ongeldige opdracht')
        title=safe_title(data.get('title'))
        device=safe_title(data.get('device'))[:100]
        with db() as d:
            row=d.execute("""SELECT payload FROM cups_archive WHERE queue=? AND cid=? AND created=?
                             AND local_id IS NULL""",(q,cid,created)).fetchone()
            if not ((row and json.loads(row['payload']).get('source')=='CUPS') or
                    any(j['id']==cid and j['queue']==q and j['created']==created for j in remote)):
                raise HTTPException(409,'Ververs de wachtrij en probeer opnieuw.')
            d.execute("""INSERT INTO ipp_sources(queue,cid,created,custom_title,custom_device)
                         VALUES(?,?,?,?,?) ON CONFLICT(queue,cid,created) DO UPDATE SET
                         custom_title=excluded.custom_title,custom_device=excluded.custom_device""",
                      (q,cid,created,title,device))
        return True
    if a=='ink-refresh':
        with lock:
            if not status.get('usb'): raise HTTPException(409,'Epson niet via USB verbonden')
            if not any(x['name']==epson for x in status.get('printers',[])):
                raise HTTPException(409,'Epson-wachtrij ontbreekt in CUPS')
            if not status.get('inkReading') and not status.get('inkPending'):
                status.update(inkPending=now(),usbRetry=0,retryAt=0)
        return True
    if a in ('logs','check','fix','enable','avahi','cups','sleep-on','sleep-off'):
        result=helper(a)
        if a.startswith('sleep'): status['usb']=usb()
        if a!='logs':
            names={'fix':'Configuratie herstellen','enable':'Wachtrij hervatten','avahi':'Avahi herstarten','cups':'CUPS herstarten'}
            short=explain(result) if a=='check' else 'CUPS-configuratie hersteld. Herstart CUPS om de wijziging te laden.' if a=='fix' and 'Opgeslagen' in result else ' · '.join(filter(None,(names.get(a),result.strip()[:250])))
            with db() as d: event(d,short)
            if a in ('check','fix'): return short+'\n\nTechnische details\n'+result
        return result
    with db() as d:
        if a=='batch':
            ids=data.get('ids')
            if not isinstance(ids,list) or not ids or not all(type(i)==int for i in ids):
                raise HTTPException(400,'Ongeldige selectie')
            for i in ids:
                r=d.execute("SELECT * FROM jobs WHERE state='Concept' AND id=?",(i,)).fetchone()
                if not r: raise HTTPException(409,'Selectie gewijzigd')
                set_job_options(d,r,data)
                change(d,r,'Wacht')
            return True
        if a in ('guest','pause'):
            put(d,a,'0' if get(d,a)=='1' else '1')
            event(d,('Gasttoegang' if a=='guest' else 'Wachtrij pauzeren')+' · '+('aan' if get(d,a)=='1' else 'uit'))
            return True
        if a=='queue':
            if data.get('v') not in [x['name'] for x in status.get('printers') or []]: raise HTTPException(400,'Onbekende printer')
            global printer
            choose_default(d,data['v'])
            return True
        if a=='testpage':
            if data.get('v') not in [x['name'] for x in status.get('printers') or []]: raise HTTPException(400,'Onbekende printer')
            if demo: cid=0
            else:
                # Goes straight to CUPS with the queue defaults, outside the CUPSLink queue.
                try: cid=connection().printTestPage(data['v'],title='CUPSLink testpagina')
                except Exception as e: raise HTTPException(409,'CUPS weigerde de testpagina: '+str(e)[:200])
            event(d,f'Testpagina naar CUPS · {data["v"]} · CUPS-opdracht {cid}')
            return True
        if a=='defaults':
            opts=validate(data.get('opts'),1)
            if not set(opts)<={'PageSize','MediaType','Ink','fit-to-page'}: raise HTTPException(400,'Ongeldige standaardinstelling')
            if not {'PageSize','MediaType','Ink'}<=opts.keys(): raise HTTPException(400,'Kies formaat, papier en kleur.')
            if not demo and (printer!=epson or data.get('queue',printer)!=printer):
                raise HTTPException(409,'De standaardprinter is gewijzigd. Open de instellingen opnieuw.')
            # The CUPS queue default also covers jobs from other computers on the network.
            result='' if demo else helper(' '.join(['defaults',printer]+[k+'='+opts[k] for k in ('PageSize','MediaType','Ink')]))
            if not demo and not result.strip().endswith('Gecontroleerd'): raise HTTPException(409,'Standaarden niet bevestigd · '+result.strip()[-230:])
            put(d,'defaults',json.dumps(opts))
            event(d,'Standaardinstellingen opgeslagen voor CUPSLink en de CUPS-wachtrij')
            return True
        if a=='days' and str(data.get('v')) in ['0','1','7','30']:
            put(d,'days',str(data['v']))
            return True
        r=d.execute('SELECT * FROM jobs WHERE id=?',(data.get('id'),)).fetchone()
        if not r: raise HTTPException(404,'Opdracht ontbreekt')
        s=r['state']
        if a=='copy' and s in done and file(r).exists(): return add(d,r['name'],file(r),{k:v for k,v in json.loads(r['options']).items() if k!='black-only'},r['pages'],queue=r['queue'])
        if a in ('edit','send') and s in (*pending,'Concept'):
            set_job_options(d,r,data)
            if s=='Concept' and a=='send': change(d,r,'Wacht')
        elif a=='black' and s in pending and r['queue']==epson:
            opts=json.loads(r['options'])
            size=opts.get('PageSize','A4')
            paper=opts.get('MediaType','')
            opts.update({'Ink':'MONO','PageSize':size[1:] if size in borderless else size,'MediaType':paper if paper.startswith(('PLAIN','ENV')) else 'PLAIN_NORMAL','black-only':'1'})
            d.execute('UPDATE jobs SET options=? WHERE id=?',(json.dumps(opts),r['id']))
            change(d,r,'Wacht','Zwart-wit zonder kleurinkt')
        elif a=='hold' and s=='Wacht': change(d,r,'Gepauzeerd')
        elif a=='resume' and s=='Gepauzeerd': change(d,r,'Wacht')
        elif a=='cancel' and s in (*pending,'Concept'): change(d,r,'Geannuleerd')
        elif a=='failed' and s in ('Voltooid','Verstuurd'): change(d,r,'Niet geprint','Handmatig gemeld',r['cid'])
        elif a=='release' and s=='Controle': change(d,r,'Mislukt','Controle afgesloten door beheerder',r['cid'])
        elif a=='stop' and s=='Bij CUPS':
            try: connection().cancelJob(r['cid'])
            except Exception as e: raise HTTPException(409,str(e))
            event(d,'Annulering aangevraagd bij CUPS')
        elif a in ('up','down') and s in pending:
            order='< ? ORDER BY pos DESC' if a=='up' else '> ? ORDER BY pos'
            other=d.execute("SELECT * FROM jobs WHERE state IN ('Wacht','Gepauzeerd') AND pos "+order+' LIMIT 1',(r['pos'],)).fetchone()
            if other: d.executemany("UPDATE jobs SET pos=? WHERE id=?",[(r['pos'],other['id']),(other['pos'],r['id'])])
        else: raise HTTPException(409,'Status gewijzigd. Vernieuw de lijst.')
        return True

@app.get('/preview/{i}/{page}')
def preview(i:int,page:int):
    with db() as d:
        r=d.execute('SELECT * FROM jobs WHERE id=?',(i,)).fetchone()
        if not r or not file(r).exists() or not 1<=page<=r['pages']: raise HTTPException(404)
    png=subprocess.check_output(['/usr/bin/pdftoppm','-singlefile','-f',str(page),'-scale-to','1000','-png',str(file(r))],timeout=15)
    return Response(png,media_type='image/png')
