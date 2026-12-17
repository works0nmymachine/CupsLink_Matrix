import os,tempfile,unittest,io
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

class TestQueue(unittest.TestCase):
    def setUp(self):
        with app.db() as d:
            d.execute('DELETE FROM jobs')
            d.execute('DELETE FROM settings')
        app.password('example-only-123')
        self.client=TestClient(app.app)
        self.client.headers['X-CUPSLink']='1'
        self.assertEqual(self.client.get('/state').status_code,401)
        self.assertEqual(self.client.post('/login',json={'password':'example-only-123'}).status_code,200)
        self.c=Printer()
        self.p={'printer-is-accepting-jobs':True,'printer-state':3}
    def upload(self,data=b'Hello',name='test.txt'):
        r=self.client.post('/upload',content=data,headers={'Content-Type':'application/octet-stream','X-Name':name})
        self.assertEqual(r.status_code,200,r.text)
        return r.json()
    def act(self,a,i=None,opts={}):
        return self.client.post('/action',json=dict(a=a,id=i,opts=opts))
    def rows(self): return self.client.get('/state').json()['jobs']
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
        app.cycle(self.c,self.p,{133:{'job-state':9}},True)
        self.assertEqual(self.rows()[1]['state'],'Voltooid')
        self.assertEqual(len(self.c.titles),1)
        self.assertEqual(self.act('copy',i).status_code,200)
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
        app.cycle(self.c,self.p,{201:{'job-name':self.c.titles[0],'job-state':9}},True)
        self.assertEqual(self.rows()[0]['state'],'Voltooid')
    def test_batch_rollback(self):
        i=self.upload()
        self.assertEqual(self.client.post("/action",json=dict(a="batch",ids=[i,999],opts={})).status_code,409)
        self.assertEqual(self.rows()[0]["state"],"Concept")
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

if __name__=='__main__': unittest.main()
