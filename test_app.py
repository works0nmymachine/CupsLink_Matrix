import os,tempfile,unittest,io
from pathlib import Path
from fastapi.testclient import TestClient
from PIL import Image
tmp=tempfile.TemporaryDirectory()
os.environ.update(STATE_DIRECTORY=tmp.name,DEMO="1")
import app

class Printer:
    def __init__(self): self.titles=[]
    def printFile(self,printer,path,title,opts):
        self.titles.append(title)
        return 133

epson='''Printer Name: Unknown
Status: Error
Error: Ink out
Ink Levels:
                Ink color       Percent remaining
              Photo Black                      52
                   Yellow                       9
                  Magenta                      18
                     Cyan                       0

Job Name: unknown
'''
idle=dict(state='Idle',error='',ink={},checked=0)
class TestQueue(unittest.TestCase):
    def setUp(self):
        with app.db() as d:
            d.execute('DELETE FROM jobs')
            d.execute('DELETE FROM cups_archive')
            d.execute('DELETE FROM ipp_titles')
            d.execute('DELETE FROM ipp_sources')
            d.execute('DELETE FROM settings')
        app.password('example-only-123')
        self.client=TestClient(app.app)
        self.client.headers['X-CUPSLink']='1'
        self.assertEqual(self.client.get('/state').status_code,401)
        self.assertEqual(self.client.post('/login',json={'password':'example-only-123'}).status_code,200)
        self.c=Printer()
        app.status.update(ink=None,asked=0)
        self.p={'printer-is-accepting-jobs':True,'printer-state':3}
    def upload(self,data=b'Hello',name='test.txt'):
        r=self.client.post('/upload',content=data,headers={'Content-Type':'application/octet-stream','X-Name':name})
        self.assertEqual(r.status_code,200,r.text)
        return r.json()
    def act(self,a,i=None,opts={}):
        return self.client.post('/action',json=dict(a=a,id=i,opts=opts))
    def rows(self): return self.client.get('/state').json()['jobs']
    def test_printer_access(self):
        from unittest.mock import patch
        with patch.object(app,'demo',False),patch.object(app,'printer_command') as cmd:
            self.act('guest')
            self.client.post('/logout',json={})
            for op in ('add','edit','discover','remove','verify','drivers','names'):
                self.assertEqual(self.client.post('/printers',json={'op':op}).status_code,403)
            cmd.assert_not_called()

    def test_manage_api(self):
        from unittest.mock import patch
        post=lambda **data:self.client.post('/printers',json=data)
        with patch.object(app,'demo',False),patch.object(app,'connection') as conn,patch.object(app,'printer_command',return_value=True) as cmd,patch.object(app,'verify_printer',return_value='usb://M/P') as verify:
            conn.return_value.getPrinters.return_value={'Laser':{'printer-info':'Office'}}
            self.assertEqual(post(op='add',name='Laser',uri='usb://M/P',driver='test',label='Office').status_code,200)
            verify.assert_called_once()
            self.assertEqual(app.status['printers'][0]['info'],'Office')
            self.assertEqual(post(op='edit',name='Laser',label='Test').status_code,409)
            self.assertEqual(post(op='remove',name=app.printer).status_code,409)
            i=self.upload()
            with app.db() as d: d.execute("UPDATE jobs SET queue='Laser' WHERE id=?",(i,))
            self.assertEqual(post(op='remove',name='Laser',confirm='Laser').status_code,409)
            self.assertEqual(cmd.call_count,2)

    def test_names_and_default_sync(self):
        from unittest.mock import patch
        row={'printer-info':'Epson thuis','printer-is-shared':True}
        with patch.object(app,'demo',False),patch.object(app,'connection') as conn,patch.object(app,'printer_command') as cmd,patch.object(app,'printer',app.printer),patch.dict(app.status):
            conn.return_value.getPrinters.return_value={'Epson':row}
            post=lambda **data:self.client.post('/printers',json=dict(op='names',name='Epson',**data))
            current=lambda:self.client.get('/state').json()['status']['printers'][0]
            with app.db() as d: app.put(d,'local-name:Epson','Bureau')
            self.assertEqual(post(label='Epson thuis').status_code,200)
            self.assertEqual(current()['info'],'Epson thuis')
            self.assertEqual(post(label='Nieuw').status_code,409)
            row['printer-info']='Nieuw'
            self.assertEqual(post(label='Nieuw').status_code,200)
            cmd.assert_called_with(dict(op='names',name='Epson',label='Nieuw'))
            self.assertEqual(current()['info'],'Nieuw')
            self.assertEqual(post(label='').status_code,400)
            self.assertEqual(post(label='A',local='B',linked=False).status_code,400)
            self.assertEqual(self.client.post('/printers',json=dict(op='alias',name='Epson',alias='Test')).status_code,400)
            choose=lambda:self.client.post('/action',json=dict(a='queue',v='Epson'))
            old=app.printer
            cmd.side_effect=app.HTTPException(409,'Niet bevestigd')
            self.assertEqual(choose().status_code,409)
            self.assertEqual(app.printer,old)
            cmd.side_effect=None
            self.assertEqual(choose().status_code,200)
            cmd.assert_called_with({'op':'default','name':'Epson'})
            self.assertEqual(app.printer,'Epson')
            self.assertEqual(app.status['serverDefault'],'Epson')

    def test_manage_helper(self):
        import admin,sys,io
        from unittest.mock import patch,Mock
        cups=Mock()
        c=cups.Connection.return_value
        c.getPrinters.return_value={'Office':{'device-uri':'usb://A/B'}}
        c.getClasses.return_value={}
        c.getJobs.return_value={}
        c.getDefault.return_value='Office'
        with patch.dict(sys.modules,{'cups':cups}),patch('builtins.open',side_effect=lambda *a:io.StringIO()),patch('fcntl.flock'),patch.object(admin,'usb_devices',return_value=['usb://C/D','usb://A/B']),patch.object(admin,'drivers',return_value={'model.ppd':'Brand'}),patch.object(admin.subprocess,'run') as run:
            run.return_value.returncode=0
            new=dict(op='add',name='Kitchen',label='Keuken',uri='usb://C/D',driver='model.ppd',shared=True)
            for args in [dict(name='office'),dict(name='-p'),dict(driver='/tmp/test'),dict(driver='everywhere'),dict(uri='usb://A/B'),dict(uri='usb://unknown')]:
                with self.assertRaises(ValueError): admin.manage({**new,**args})
            with self.assertRaises(ValueError): admin.manage(dict(op='remove',name='Office',confirm='Office'))
            run.assert_not_called()
            self.assertTrue(admin.manage(dict(op='names',name='Office',label='Thuis')))
            c.setPrinterInfo.assert_called_with('Office','Thuis')
            self.assertTrue(admin.manage(dict(op='default',name='Office')))
            c.setDefault.assert_called_with('Office')
            c.getDefault.return_value='Other'
            with self.assertRaises(ValueError): admin.manage(dict(op='default',name='Office'))
            c.getDefault.return_value='Office'
            self.assertTrue(admin.manage(new))
            self.assertIn('printer-is-shared=true',run.call_args.args[0])
            self.assertTrue(admin.manage(dict(op='edit',name='Office',label='Study')))
            self.assertNotIn('-v',run.call_args.args[0])
            c.getDefault.return_value=None
            c.getJobs.return_value={7:{'job-printer-uri':'ipp://localhost/printers/Office'}}
            with self.assertRaises(ValueError): admin.manage(dict(op='remove',name='Office',confirm='Office'))
            c.getJobs.return_value={}
            with self.assertRaises(ValueError): admin.manage(dict(op='remove',name='Office',confirm='Other'))
            self.assertTrue(admin.manage(dict(op='remove',name='Office',confirm='Office')))
            self.assertEqual(run.call_args.args[0],['/usr/sbin/lpadmin','-x','Office'])

    def test_network_printer(self):
        import admin
        from unittest.mock import patch
        with patch.object(admin.subprocess,'check_output',return_value='192.168.10.1 '):
            self.assertEqual(admin.network_uri('192.168.10.2'),'ipp://192.168.10.2/ipp/print')
            for uri in ['file:///tmp/x','ipp://u:p@printer','127.0.0.1','192.168.10.1','192.168.10.3:8080','169.254.169.254','1.1.1.1']:
                with self.assertRaises(ValueError): admin.network_uri(uri)
            with patch.object(admin.subprocess,'run') as run:
                run.return_value.returncode=1
                with self.assertRaises(app.HTTPException): app.verify_printer('192.168.10.2')
                run.return_value.returncode=0
                self.assertEqual(app.verify_printer('192.168.10.2'),'ipp://192.168.10.2/ipp/print')
    def test_escputil_device_disappeared(self):
        from unittest.mock import patch,Mock
        node=Mock(name='usb')
        node.name='lp0'
        dev=Mock()
        node.__truediv__=Mock(return_value=Mock())
        node.__truediv__.return_value.resolve.return_value.parent=dev
        dev.__truediv__=Mock(side_effect=lambda k:Mock(read_text=lambda:'04b8' if k=='idVendor' else '08bf'))
        result=Mock(stdout=b'',stderr=b'Cannot write to /dev/usb/lp0: No such device')
        with patch.object(app.Path,'glob',return_value=[node]),patch.object(app.Path,'exists',return_value=True),patch.object(app.subprocess,'run',return_value=result),patch.object(app,'leave_d4') as cleanup:
            app.status['stale']=False
            self.assertIsNone(app.probe())
            self.assertTrue(app.status['usbLost'])
            cleanup.assert_not_called()
    def test_recover_usb(self):
        from unittest.mock import patch
        app.status.update(usb='on',printers=[{'name':app.epson}],blocked=True,on=app.now(),ink=None)
        def lost():
            app.status.update(usbLost=True,why='Geen USB-poort')
        with patch.object(app,'probe',side_effect=lost) as probe:
            self.act('ink-refresh')
            app.inspect(self.p,{},True)
            self.assertTrue(app.status['inkPending'])
            self.assertEqual(app.status['usbRetry'],1)
            app.status['retryAt']=0
            app.inspect(self.p,{9:{'job-state':5}},True)
            self.assertEqual(probe.call_count,1)
            probe.side_effect=lambda: app.parse(epson)
            app.inspect(self.p,{},True)
            self.assertEqual(probe.call_count,2)
            self.assertFalse(app.status['inkPending'])
            self.assertEqual(app.status['ink']['ink']['Zwart'],52)
        app.inspect(self.p,{},False)
        self.assertIn('Geen USB',app.status['why'])
        app.inspect(self.p,{},True)
        self.assertEqual(app.status['why'],'')
        app.inspect(self.p,{},False)

    def test_managed_class_and_test_page(self):
        from unittest.mock import Mock,patch
        c=Mock()
        c.getPrinters.return_value={'Epson':{},'Home':{},'Laser':{}}
        c.getClasses.return_value={'Home':['Epson']}
        with patch('admin.aliases',return_value={'Epson':'Home'}),patch.dict(app.status),patch.object(app,'remote',[]):
            app.status['printers']=app.printers(c)
            self.assertEqual([x['name'] for x in app.status['printers']],['Epson','Laser'])
            j={'job-printer-uri':'ipp://matrix/classes/Home','job-state':5,'job-name':'Test Page',
               'job-state-message':'Processing','time-at-creation':100}
            app.update_remote({140:j})
            self.assertEqual(app.remote[0]['queue'],'Epson')
            self.assertEqual(app.remote[0]['detail'],'Processing')
            j['job-printer-uri']='ipp://matrix/printers/Home'
            j['job-state']=8
            app.update_remote({140:j})
            self.assertEqual(app.remote,[])
            app.archive_jobs({140:j},['Epson','Laser'])
            self.assertEqual(self.client.get('/state').json()['archive'][0]['queue'],'Epson')
            c.getClasses.return_value={'Home':['Laser','Epson']}
            self.assertEqual(len(app.printers(c)),3)

    def test_usb_checked_at_request(self):
        from unittest.mock import patch
        with patch.object(app,'demo',False),patch.dict(app.status),patch.object(app,'now',side_effect=lambda:clock[0]):
            read=lambda:self.client.get('/state').json()['status']
            clock=[app.sessions[self.client.cookies['cl-http']]-100]
            with patch.object(app,'usb',return_value='on'): v=read()
            self.assertEqual((v['usb'],v['usbSeen'],v['usbChecked']),('on',clock[0],clock[0]))
            seen=clock[0];clock[0]+=50
            with patch.object(app,'usb',return_value=''): v=read()
            self.assertEqual((v['usb'],v['usbSeen'],v['usbChecked']),('',seen,clock[0]))

    def test_testpage(self):
        from unittest.mock import Mock,patch
        c=Mock()
        c.printTestPage.return_value=77
        j={'job-printer-uri':'ipp://localhost/printers/Epson','job-state':5,'time-at-creation':app.now()}
        with patch.object(app,'demo',False),patch.object(app,'connection',return_value=c),patch.object(app,'remote',[]),patch.dict(app.status,printers=[dict(name='Epson')]):
            post=lambda q:self.client.post('/action',json={'a':'testpage','v':q}).status_code
            self.assertEqual(post('Laser'),400)
            self.assertEqual(post('Epson'),200)
            c.printTestPage.assert_called_once_with('Epson',title='CUPSLink testpagina')
            app.update_remote({77:j})
            self.assertEqual(self.client.get('/state').json()['remote'][0]['name'],'Testpagina')
            self.act('guest')
            self.client.cookies.clear()
            self.assertEqual(post('Epson'),403)

    def test_alias_retirement(self):
        import retire_alias as m
        import sqlite3,json
        from unittest.mock import Mock
        c=Mock()
        q,a=m.QUEUE,m.ALIAS
        classes={a:[q],'Other':['Laser']}
        c.getClasses.side_effect=lambda:dict(classes)
        c.addPrinterToClass.side_effect=lambda name,new:classes.update({new:[name]})
        c.deleteClass.side_effect=lambda name:classes.pop(name)
        c.getPrinterAttributes.return_value={'printer-is-accepting-jobs':True,'printer-state':3,'printer-is-shared':True}
        c.getPrinters.return_value={q:{'device-uri':'usb://EPSON/XP'}}
        c.getDefault.return_value=None
        with tempfile.TemporaryDirectory() as t:
            folder=Path(t)
            links=folder/'mapping.json'
            db=folder/'test.db'
            with sqlite3.connect(db) as d:
                d.executescript("CREATE TABLE settings(k TEXT PRIMARY KEY,v TEXT);CREATE TABLE jobs(queue TEXT,state TEXT);")
            links.write_text(json.dumps({q:a,'Laser':'Other'}))
            classes[a].append('Laser')
            with self.assertRaises(ValueError): m.retire(c,folder,links,db)
            classes[a]=[q]
            c.getDefault.return_value=a
            with self.assertRaises(ValueError): m.retire(c,folder,links,db)
            c.getDefault.return_value=None
            waiting={141:{'job-printer-uri':'ipp://localhost/printers/'+q,'job-state':3}}
            c.getJobs.side_effect=[{140:{}},{},{141:{'job-printer-uri':'ipp://localhost/classes/'+a}},waiting,waiting]
            with self.assertRaises(ValueError): m.retire(c,folder,links,db)
            with self.assertRaises(ValueError): m.retire(c,folder,links,db)
            c.acceptJobs.assert_called_once_with(a)
            c.deleteClass.assert_not_called()
            m.retire(c,folder,links,db)
            m.retire(c,folder,links,db)
            c.deleteClass.assert_called_once_with(a)
            self.assertEqual(classes,{'Other':['Laser']})
            self.assertEqual(json.loads(links.read_text()),{'Laser':'Other'})
            m.restore(c,folder,links)
            self.assertEqual(classes[a],[q])
            self.assertEqual(json.loads(links.read_text())[q],a)
            c.deletePrinter.assert_not_called()

    def test_manual_ink_after_timeout(self):
        from unittest.mock import patch
        app.status.update(usb='on',printers=[{'name':app.epson}],blocked=True,on=app.now(),ink=None)
        with patch.object(app,'probe',return_value=app.parse(epson)) as probe:
            self.assertEqual(self.act('ink-refresh').status_code,200)
            self.act('ink-refresh')
            app.inspect(self.p,{1:{'job-state':5}},True)
            probe.assert_not_called()
            self.assertTrue(app.status['inkPending'])
            app.inspect(self.p,{},True)
            app.inspect(self.p,{},True)
            probe.assert_called_once()
            self.assertFalse(app.status['blocked'])
            self.assertFalse(app.status['inkPending'])
            self.assertEqual(app.status['ink']['ink']['Zwart'],52)
            probe.return_value=None
            self.act('ink-refresh')
            app.inspect(self.p,{},True)
            self.assertTrue(app.status['blocked'])
            self.assertEqual(app.status['last']['ink']['Zwart'],52)
        self.act('guest')
        self.client.post('/logout',json={})
        self.assertEqual(self.act('ink-refresh').status_code,403)
        app.inspect(self.p,{},False)
    def test_other_queue(self):
        from unittest.mock import Mock
        app.status.update(printers=[{'name':app.epson},{'name':'Laser'}],ink={'error':'leeg'})
        i=self.upload()
        self.act('send',i)
        other=self.upload()
        send=lambda name:self.client.post('/action',json=dict(a='send',id=other,queue=name,opts={'copies':'2','Ink':'MONO'}))
        self.assertEqual(send('Missing').status_code,400)
        self.assertEqual(send('Laser').status_code,200)
        c=Mock()
        c.printFile.return_value=512
        app.cycle(c,self.p,{},False,target=app.epson)
        c.printFile.assert_not_called()
        app.cycle(c,self.p,{},True,target='Laser')
        self.assertEqual(c.printFile.call_args.args[0],'Laser')
        self.assertEqual(c.printFile.call_args.args[-1],{'copies':'2'})
        app.cycle(c,self.p,{512:{'job-state':9}},True,target='Laser')
        rows=self.rows()
        self.assertEqual((rows[0]['queue'],rows[0]['state']),(app.epson,'Wacht'))
        self.assertEqual((rows[1]['queue'],rows[1]['state']),('Laser','Voltooid'))
        jobs={513:{'job-printer-uri':'ipp://localhost/printers/Laser','job-state':9,'time-at-creation':101}}
        app.archive_jobs(jobs,[app.epson,'Laser'])
        self.assertEqual(self.client.get('/state').json()['archive'][0]['queue'],'Laser')
    def test_queue(self):
        i=self.upload()
        self.assertTrue(self.client.get(f'/preview/{i}/1').content.startswith(b'\x89PNG'))
        j=self.upload(self.client.get(f'/pdf/{i}').content,'file.pdf')
        self.assertEqual(self.act('send',i,{'page-ranges':'2'}).status_code,400)
        for k in (i,j): self.assertEqual(self.act('send',k).status_code,200)
        self.act('up',j)
        self.assertEqual(self.rows()[0]['id'],j)
        self.act('hold',j)
        app.cycle(self.c,self.p,{},False)
        self.assertFalse(self.c.titles)
        app.cycle(self.c,self.p,{},True)
        self.assertEqual(self.rows()[1]['cid'],133)
        self.act('resume',j)
        self.finish({133:{'job-state':9}},idle)
        self.assertEqual(self.rows()[1]['state'],'Voltooid')
        self.assertEqual(len(self.c.titles),1)
        self.assertEqual(self.act('copy',i).status_code,200)
    def finish(self,jobs,look,wait=30):
        app.cycle(self.c,self.p,jobs,True)
        self.assertEqual([r['state'] for r in self.rows() if r['detail']==app.checking],['Bij CUPS'])
        with app.db() as d: d.execute('UPDATE jobs SET updated=updated-? WHERE detail=?',(wait,app.checking))
        app.cycle(self.c,self.p,jobs,True,look)
    def test_parse(self):
        r=app.parse(epson)
        self.assertEqual(r['error'],'Vervang cartridge: Blauw (cyaan)')
        self.assertEqual(r['ink'],{'Zwart':52,'Geel':9,'Rood (magenta)':18,'Blauw (cyaan)':0})
        self.assertEqual(app.parse('Status: Idle\n')['error'],'')
        self.assertIsNone(app.parse(''))
    def test_printer_error(self):
        app.status['ink']=app.parse(epson)
        i=self.upload()
        self.act('send',i)
        app.cycle(self.c,self.p,{},True)
        self.assertFalse(self.c.titles)
        app.status['ink']=idle
        app.cycle(self.c,self.p,{},True)
        self.finish({133:{'job-state':9}},app.parse(epson))
        self.assertEqual(self.rows()[0]['state'],'Niet geprint')
        app.clean()
        self.assertEqual(self.act('copy',i).status_code,200)
    def test_no_answer(self):
        i=self.upload()
        self.act('send',i)
        app.cycle(self.c,self.p,{},True)
        self.finish({133:{'job-state':9}},None)
        self.assertEqual(self.rows()[0]['state'],'Bij CUPS')
        with app.db() as d: d.execute('UPDATE jobs SET updated=updated-200')
        app.cycle(self.c,self.p,{133:{'job-state':9}},True)
        self.assertEqual(self.rows()[0]['state'],'Verstuurd')
        self.assertEqual(self.act('failed',i).status_code,200)
        self.assertEqual(self.rows()[0]['state'],'Niet geprint')
    def test_usb_sleep(self):
        import admin,pathlib
        with tempfile.TemporaryDirectory() as t:
            t=pathlib.Path(t)
            for name,product in (('1-3','08bf'),('1-4','9999')):
                (t/name/'power').mkdir(parents=True)
                (t/name/'idVendor').write_text('04b8\n')
                (t/name/'idProduct').write_text(product+'\n')
                (t/name/'power/control').write_text('on')
            admin.usb_sleep('auto',t/'rule',t)
            self.assertEqual((t/'1-3/power/control').read_text(),'auto')
            self.assertEqual((t/'1-4/power/control').read_text(),'on')
            self.assertIn('ATTR{power/control}="auto"',(t/'rule').read_text())
        old=app.helper
        app.helper=lambda a:a
        try: self.assertEqual(self.act('sleep-on').json(),'sleep-on')
        finally: app.helper=old
        self.act('guest')
        self.client.post('/logout',json={})
        self.assertEqual(self.act('sleep-on').status_code,403)
    def test_stuck(self):
        busy={'printer-state':4}
        app.status['since']=0
        self.assertFalse(app.stuck(busy,{1:{'job-state':7}}))
        app.status['since']-=90
        self.assertTrue(app.stuck(busy,{1:{'job-state':7}}))
        self.assertFalse(app.stuck(busy,{1:{'job-state':5}}))
    def test_explain(self):
        old=app.helper
        app.helper=lambda a:'Unknown directive JobPrivateValues on line 141 of /etc/cups/cupsd.conf.'
        try: self.assertIn('regel 141',self.act('check').json())
        finally: app.helper=old
        e=self.client.get('/state').json()['events'][0]['msg']
        self.assertIn('wordt genegeerd',e)
        self.assertNotIn('Unknown',e)
        app.helper=lambda a:'"/etc/cups/cupsd.conf" is OK.\nOpgeslagen. Back-up x'
        try: self.act('fix')
        finally: app.helper=old
        self.assertTrue(self.client.get('/state').json()['events'][0]['msg'].startswith('CUPS-configuratie hersteld'))
        self.assertIn('in orde',app.explain('"/etc/cups/cupsd.conf" is OK.'))
    def test_probe_reason(self):
        self.assertIsNone(app.probe()) if not list(app.Path('/sys/class/usbmisc').glob('lp*')) else None
        self.assertIn('why',app.status)
    def test_options(self):
        i=self.upload()
        photo={'PageSize':'T4X6FULL','MediaType':'PMPHOTO_HIGH','Ink':'COLOR'}
        self.assertEqual(self.act('send',i,{**photo,'MediaType':'PLAIN_HIGH'}).status_code,400)
        self.assertEqual(self.act('send',i,{'ColorModel':'Gray'}).status_code,400)
        self.assertEqual(self.client.get('/state').json()['defaults'],app.defaults)
        self.assertEqual(self.act('defaults',0,{'copies':'9'}).status_code,400)
        self.assertEqual(self.act('defaults',0,photo).status_code,200)
        self.assertEqual(self.client.get('/state').json()['defaults'],photo)
        self.assertEqual(self.act('send',i,photo).status_code,200)
        seen=[]
        self.c.printFile=lambda q,p,t,o: seen.append(o) or 133
        app.cycle(self.c,self.p,{},True)
        self.assertEqual(seen,[photo])
    def test_black_only(self):
        sent=[]
        self.c.printFile=lambda q,p,t,o: sent.append(o) or 133
        app.status['ink']=app.parse(epson)
        first=self.upload()
        second=self.upload()
        self.act('send',first,{'PageSize':'A4'})
        self.act('send',second,{'PageSize':'TA4','MediaType':'PMPHOTO_HIGH','Ink':'COLOR'})
        self.assertEqual(self.act('black',second).status_code,200)
        app.cycle(self.c,self.p,{},True)
        self.assertEqual(sent,[{'PageSize':'A4','MediaType':'PLAIN_NORMAL','Ink':'MONO'}])
        self.finish({133:{'job-state':9}},app.parse(epson))
        self.assertEqual([r['state'] for r in self.rows()],['Wacht','Verstuurd'])
        app.cycle(self.c,self.p,{},True)
        self.assertEqual(len(sent),1)
        app.status['ink']=app.parse(epson.replace('Photo Black                      52','Photo Black                       0'))
        self.act('black',first)
        app.cycle(self.c,self.p,{},True)
        self.assertEqual(len(sent),1)
    def test_import_138_with_pycups_filter(self):
        class Cups:
            def getJobs(self,which_jobs,requested_attributes):
                if 'job-id' not in requested_attributes:
                    return {}
                return {i:self.getJobAttributes(i) for i in range(1,139)}
            def getJobAttributes(self,i):
                return {'job-id':i,'job-state':9,'time-at-creation':100+i,
                        'job-printer-uri':'ipp://localhost/printers/'+app.printer.lower()+'/'}
        c=Cups()
        expected=set(range(1,139))
        self.assertEqual(set(app.read_jobs(c)),expected)
        for _ in range(2):
            self.assertEqual(app.archive_jobs(app.migration_jobs(c,expected)),138)
        with app.db() as d:
            self.assertEqual({r['id'] for r in app.archived(d)},expected)
            self.assertEqual(len(app.archived(d)),138)
        self.assertEqual(self.rows(),[])
        c.getJobs=lambda **kwargs: {}
        self.assertEqual(set(app.migration_jobs(c,expected)),expected)
        c.getJobAttributes=lambda i: {'job-state':9,'job-printer-uri':'ipp://localhost/printers/Other'}
        with self.assertRaises(SystemExit): app.migration_jobs(c,{1})
    def test_merge_history(self):
        i=self.upload()
        self.act('send',i)
        app.cycle(self.c,self.p,{},True)
        entries={k:{'job-name':'zelfde naam','time-at-creation':100+k,
                    'job-printer-uri':'ipp://localhost/printers/'+app.printer,
                    'job-state':9} for k in range(1,239)}
        entries[133]['job-name']=self.c.titles[0]
        entries[2]['job-state']=8
        entries[3]['job-state']=5
        entries[4]['job-printer-uri']='ipp://localhost/printers/Other'
        for _ in range(2): self.assertEqual(app.archive_jobs(entries),236)
        app.archive_jobs({})
        app.clean()
        rows=self.client.get('/state').json()['archive']
        self.assertEqual(len(rows),235)
        self.assertFalse({133,3,4}&{r['id'] for r in rows})
        self.assertEqual(next(r for r in rows if r['id']==2)['state'],'Mislukt')
        self.assertEqual(len(self.rows()),1)
        self.assertEqual(len(self.c.titles),1)
        self.act('guest')
        recent=app.now()-60
        app.archive_jobs({300:{'job-name':'Geheim.pdf','time-at-creation':recent,'job-state':9,'job-originating-host-name':'laptop',
                               'job-printer-uri':'ipp://localhost/printers/'+app.printer}})
        self.client.post('/logout',json={})
        # Jobs older than 7 days stay hidden for guests. Names and devices always do.
        state=self.client.get('/state')
        self.assertEqual(state.json()['archive'],[dict(id=300,queue=app.printer,created=recent,state='Voltooid',source='CUPS',name='Privé')])
        self.assertNotIn('Geheim',state.text)
    def test_queue_defaults(self):
        import tempfile,admin
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp,'Q.ppd').write_text('*PageSize A4/A4: ""\n*MediaType PLAIN_NORMAL/Plain: ""\n*Ink MONO/Mono: ""\n')
            calls=[]
            old=admin.run
            admin.run=lambda *a: calls.append(a) or True
            try:
                with Path(tmp,'Q.ppd').open('a') as f:
                    f.write('*DefaultPageSize: A4\n*DefaultMediaType: PLAIN_NORMAL\n*DefaultInk: MONO\n')
                self.assertTrue(admin.defaults(['Q','PageSize=A4','MediaType=PLAIN_NORMAL','Ink=MONO'],Path(tmp)))
                self.assertEqual(calls[-1],('/usr/sbin/lpadmin','-p','Q','-o','PageSize=A4','-o','MediaType=PLAIN_NORMAL','-o','Ink=MONO'))
                for bad in (['Q','Ink=COLOR'],['Q','Duplex=None'],['../x','Ink=MONO'],['Nope','Ink=MONO'],['Q','Ink=MONO;rm']):
                    admin.defaults(bad,Path(tmp))
                self.assertEqual(len(calls),1)
                Path(tmp,'Q.ppd').write_text('*Ink MONO/Mono: ""\n*DefaultInk: COLOR\n')
                self.assertFalse(admin.defaults(['Q','Ink=MONO'],Path(tmp)))
            finally: admin.run=old
    def test_draft_quality(self):
        import tempfile,admin
        normal=b'*MediaType PLAIN_NORMAL/plain papers-Standard: "<</HWResolution[360 360]>>setpagedevice"\n'
        with tempfile.TemporaryDirectory() as tmp:
            ppd=Path(tmp,'Q.ppd')
            ppd.write_bytes(normal+b'*DefaultMediaType: PLAIN_NORMAL\n')
            calls=[]
            old=admin.run
            def run(*a):
                calls.append(a[:4])
                ppd.write_bytes(Path(a[4]).read_bytes())
                return True
            admin.run=run
            try:
                self.assertTrue(admin.draft('Q',Path(tmp)))
                self.assertTrue(admin.draft('Q',Path(tmp)))
                self.assertEqual(calls,[('/usr/sbin/lpadmin','-p','Q','-P')])
                draft=normal.replace(b'NORMAL/plain papers-Standard',b'DRAFT/plain papers-Draft')
                self.assertEqual(ppd.read_bytes(),normal+draft+b'*DefaultMediaType: PLAIN_NORMAL\n')
                ppd.write_bytes(b'*MediaType OTHER/x: ""\n')
                self.assertFalse(admin.draft('Q',Path(tmp)))
                self.assertEqual(len(calls),1)
            finally: admin.run=old
        i=self.upload()
        self.assertEqual(self.act('send',i,{'PageSize':'A4','MediaType':'PLAIN_DRAFT'}).status_code,200)
        self.assertEqual(app.defaults['MediaType'],'PLAIN_NORMAL')
    def test_leave_d4(self):
        import socket
        a,b=socket.socketpair()
        old=app.os.open
        app.os.open=lambda path,flags: os.dup(b.fileno())
        try:
            a.sendall(bytes([0,0,0,8,1,0,0x88,0]))
            self.assertTrue(app.leave_d4('/dev/usb/lp0'))
            self.assertEqual(a.recv(16),app.D4_EXIT)
            self.assertFalse(app.leave_d4('/dev/usb/lp0'))
        finally:
            app.os.open=old
            a.close();b.close()
    def test_inspect(self):
        calls=[]
        old=app.probe
        app.probe=lambda: calls.append(1) or app.parse(epson)
        try:
            app.inspect(self.p,{},False)
            self.assertIsNone(app.inspect(self.p,{},True))
            self.assertFalse(calls,'waits after power-on')
            app.status['on']-=app.WAKE
            self.assertIsNone(app.inspect({'printer-state':4},{},True))
            self.assertIsNone(app.inspect(self.p,{9:{'job-state':5}},True))
            self.assertTrue(app.inspect(self.p,{},True)['error'])
            app.status['asked']-=app.RETRY
            self.assertIsNone(app.inspect(self.p,{},True))
            self.assertEqual(len(calls),1,'no polling once read')
            self.act('send',self.upload())
            with app.db() as d: d.execute("UPDATE jobs SET state='Bij CUPS',detail=?,updated=updated-20",(app.checking,))
            app.inspect(self.p,{},True)
            app.inspect(self.p,{},True)
            self.assertEqual(len(calls),2,'one read per job')
            app.inspect(self.p,{},False)
            self.assertIsNone(app.status['ink'])
        finally: app.probe=old
    def test_inspect_timeout(self):
        calls=[]
        old=app.probe
        app.probe=lambda: calls.append(1) or app.status.update(timeout=True)
        try:
            app.inspect(self.p,{},False)
            app.inspect(self.p,{},True)
            app.status['on']-=app.WAKE
            app.inspect(self.p,{},True)
            app.status['asked']-=app.RETRY
            app.inspect(self.p,{},True)
            self.assertEqual(len(calls),1,'left alone after a timeout')
            self.assertEqual(app.status['why'],app.quiet)
            app.inspect(self.p,{},False)
            app.inspect(self.p,{},True)
            app.status['on']-=app.WAKE
            app.inspect(self.p,{},True)
            self.assertEqual(len(calls),2,'reads again after power-cycle')
        finally: app.probe=old
    def test_uncertain(self):
        i=self.upload()
        self.act('send',i)
        def fail(*args):
            self.c.titles.append(args[2])
            raise TimeoutError()
        self.c.printFile=fail
        for _ in range(3): app.cycle(self.c,self.p,{},True)
        self.assertEqual(self.rows()[0]['state'],'Controle')
        self.assertEqual(len(self.c.titles),1)
        self.finish({201:{'job-name':self.c.titles[0],'job-state':9}},idle)
        self.assertEqual(self.rows()[0]['state'],'Voltooid')
    def test_batch_rollback(self):
        i=self.upload()
        self.assertEqual(self.client.post("/action",json=dict(a="batch",ids=[i,999],opts={})).status_code,409)
        self.assertEqual(self.rows()[0]["state"],"Concept")
    def test_network_name_visibility(self):
        from unittest.mock import patch
        ts=app.now()
        j={'job-printer-uri':'ipp://localhost/printers/Epson','job-state':5,'time-at-creation':ts}
        with patch.object(app,'remote',[]):
            app.update_remote({142:j})
            app.record_title('Epson',142,ts,'','Test Page')
            read=lambda:self.client.get('/state').json()
            self.assertEqual(read()['remote'][0]['name'],'Test Page')
            app.record_title('Epson',142,ts,'C:\\private\\Maart\n2026.pdf','')
            self.assertEqual(read()['remote'][0]['name'],'Maart 2026.pdf')
            self.assertEqual(len([e for e in read()['events'] if 'Maart 2026.pdf' in e['msg']]),1)
            app.archive_jobs({142:{**j,'job-state':9}},['Epson'])
            self.assertEqual(read()['archive'][0]['name'],'Maart 2026.pdf')
            app.update_remote({142:{**j,'time-at-creation':ts+3600}})
            self.assertEqual(read()['remote'][0]['name'],'Privé')
            app.update_remote({142:j})
            self.act('guest')
            self.client.cookies.clear()
            state=read()
            self.assertFalse(state['admin'])
            self.assertNotIn('Maart 2026.pdf',str(state))
            self.assertEqual(state['remote'][0]['name'],'Privé')

    def test_network_source(self):
        from unittest.mock import patch,Mock
        ts=app.now()
        j={'job-printer-uri':'ipp://localhost/printers/Epson','job-state':5,'time-at-creation':ts}
        read=lambda:self.client.get('/state').json()
        with patch.object(app,'remote',[]),patch.object(app.threading.Thread,'start',lambda t:t.run()),patch.object(app.subprocess,'run',return_value=Mock(stdout=b'192.168.2.9 oppo.home')):
            app.update_remote({146:j})
            app.record_title('Epson',146,ts,'','','192.168.2.9')
        with patch.object(app,'remote',[]):
            app.update_remote({146:j})
            item=read()['remote'][0]
            self.assertTrue(any('oppo.home · 192.168.2.9' in e['msg'] for e in read()['events']))
            self.assertEqual((item['device'],item['ip'],item['missingTitle']),('oppo.home','192.168.2.9',True))
            # Labels saved by 0.2.10 and 0.2.11 stay visible after the editor was removed.
            with app.db() as d: d.execute("UPDATE ipp_sources SET custom_title='Les.pdf',custom_device='Mijn OPPO' WHERE cid=146")
            app.archive_jobs({146:{**j,'job-state':9}},['Epson'])
            app.update_remote({146:{**j,'time-at-creation':ts+3600}})
            self.assertNotIn('ip',read()['remote'][0])
            entry=read()['archive'][0]
            self.assertEqual((entry['name'],entry['device']),('Les.pdf','Mijn OPPO'))
            self.act('guest')
            self.client.cookies.clear()
            self.assertNotIn('192.168.2.9',str(read()))

    def test_cancel_network_job(self):
        import admin
        from unittest.mock import Mock,patch
        c=Mock()
        jobs={n:{'job-id':n,'job-printer-uri':'ipp://localhost/printers/Epson',
                 'time-at-creation':n+10,'job-state':state} for n,state in [(143,5),(144,3)]}
        c.getJobAttributes.side_effect=lambda n:jobs[n]
        c.getJobs.side_effect=lambda **kw:jobs
        c.cancelJob.side_effect=lambda n,**kw:jobs[n].update({'job-state':7})
        def command(data):
            self.assertEqual(data['op'],'cancel-network')
            return admin.cancel_network_job(c,{'Epson':{}},data['name'],data)
        with patch.object(app,'demo',False),patch.object(app,'remote',[]),patch.dict(app.status,printers=[dict(name='Epson')]),patch.object(app,'connection',return_value=c),patch.object(app,'printer_command',side_effect=command) as cmd:
            post=lambda **extra:self.client.post('/action',json={'a':'cancel-network','queue':'Epson','id':143,'created':153,**extra})
            self.assertTrue(self.act('queue-refresh').json()['refreshed'])
            self.assertEqual(post(created=999).status_code,409)
            self.assertEqual(post(queue='Laser').status_code,409)
            self.assertEqual(post(id=True).status_code,400)
            cmd.assert_not_called()
            self.assertTrue(post().json()['cancelled'])
            c.cancelJob.assert_called_once_with(143,purge_job=False)
            view=self.client.get('/state').json()
            self.assertEqual([j['id'] for j in view['remote']],[144])
            self.assertEqual(view['archive'][0]['state'],'Geannuleerd')
            self.assertEqual(post().status_code,409)
            self.act('guest')
            self.client.post('/logout',json={})
            self.assertEqual(post(id=144,created=154).status_code,403)
            cmd.assert_called_once()
            self.assertEqual(jobs[144]['job-state'],3)
            c.printFile.assert_not_called()

    def test_cancel_network_rechecks_cups(self):
        import admin
        from unittest.mock import Mock
        c=Mock()
        job={'job-id':143,'job-printer-uri':'ipp://localhost/printers/Epson','job-state':5,'time-at-creation':101}
        for change in [{'job-id':144},{'job-state':9},{'time-at-creation':100},{'job-name':'CL-'+'a'*32},{'job-printer-uri':'ipp://localhost/printers/Laser'}]:
            c.getJobAttributes.return_value={**job,**change}
            with self.assertRaises(ValueError):
                admin.cancel_network_job(c,{'Epson':{}},'Epson',dict(id=143,created=101))
        c.cancelJob.assert_not_called()

    def test_guest(self):
        self.act('guest')
        self.client.post('/logout',json={})
        self.assertEqual(self.act('fix').status_code,403)
        self.assertEqual(self.act('guest').status_code,403)
        self.assertEqual(self.client.post('/action',json={},headers={'Origin':'https://example.com'}).status_code,403)
        for fmt in ['PNG','JPEG','WEBP']:
            buf=io.BytesIO()
            Image.new('RGB',(90,90)).save(buf,fmt)
            i=self.upload(buf.getvalue(),'test.'+fmt.lower())
            self.act('cancel',i)
        app.clean()
        self.assertTrue(all(not j['available'] for j in self.rows()))

class TestBroadcast(unittest.TestCase):
    def test_settings(self):
        import admin
        self.assertFalse(admin.broadcast_settings('# Browsing Yes')['enabled'])
        self.assertTrue(admin.broadcast_settings('Browsing On\nBrowseLocalProtocols dnssd')['enabled'])
        self.assertFalse(admin.broadcast_settings('Browsing yes\nBrowseLocalProtocols none')['enabled'])

    def test_no_external_listener_changes(self):
        import admin
        from unittest.mock import Mock,patch
        with patch.object(admin.subprocess,'run',return_value=Mock(returncode=0)) as run:
            with self.assertRaises(ValueError):
                admin.broadcast(Mock(),{'Epson':{}},'Epson',{'op':'broadcast-set','enabled':True})
            run.assert_not_called()
            admin.broadcast(Mock(),{'Epson':{}},'Epson',{'op':'broadcast-start'})
            self.assertEqual(run.call_args.args[0],['/usr/bin/systemctl','enable','--now','avahi-daemon.service'])

    def test_local_service(self):
        from unittest.mock import Mock,patch
        output='Alias\nipp://matrix.local/classes/Epson\nOther\nipp://matrix.local:8631/printers/Epson2\nHome\nipp://matrix.local:8631/printers/Epson\n'
        with patch.object(app.subprocess,'run',return_value=Mock(returncode=0,stdout=output)) as run:
            self.assertEqual(app.local_announcements('Epson'),[dict(label='Home',uri='ipp://matrix.local:8631/printers/Epson')])
            self.assertIn('--local',run.call_args.args[0])
            self.assertEqual(app.local_announcements('Missing'),[])
            run.return_value.returncode=2
            self.assertIsNone(app.local_announcements('Epson'))

    def test_permission(self):
        from unittest.mock import Mock,patch
        req=Mock()
        req.state.admin=False
        with patch.object(app,'printer_command') as command:
            for op in ('broadcast-info','broadcast-set','broadcast-start'):
                with self.assertRaises(app.HTTPException) as exc: app.printer_admin(req,{'name':'Epson','op':op})
                self.assertEqual(exc.exception.status_code,403)
            command.assert_not_called()

if __name__=='__main__': unittest.main()
