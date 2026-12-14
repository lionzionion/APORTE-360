import os,tempfile,unittest
from pathlib import Path
from fastapi.testclient import TestClient

class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.env={k:os.environ.get(k) for k in ('DATABASE_URL','RENDER','APORTE_DB','APORTE_ADMIN_PASSWORD','APORTE_DIRECTOR_PASSWORD')}
        os.environ.pop('DATABASE_URL',None);os.environ.pop('RENDER',None)
        os.environ['APORTE_DB']=str(Path(cls.tmp.name)/'test.sqlite')
        os.environ['APORTE_ADMIN_PASSWORD']='test-admin-only-1234'
        os.environ['APORTE_DIRECTOR_PASSWORD']='test-director-only-1234'
        from server import app
        cls.client=TestClient(app)
        cls.auth=('admin','test-admin-only-1234')
        cls.director=('diretor','test-director-only-1234')
        cls.headers={'X-Aporte-Client':'v04'}
    @classmethod
    def tearDownClass(cls):
        cls.client.close();cls.tmp.cleanup()
        for k,v in cls.env.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v
    def operation(self):
        return dict(title='Pedido fictício',type='venda',sale='5000',materials='2500',freight='200',other='0',tax='17',commission='5',investorRate='40',minMargin='0',days='40',maxDays='90',confirmed=True,decision='Em análise',items=[dict(description='Item',quantity='100',unit='50',total='5000')])
    def test_auth(self):
        self.assertEqual(self.client.get('/api/operations').status_code,401)
        self.assertEqual(self.client.get('/api/me',auth=self.director).json()['user'],'diretor')
    def test_mutation_header(self):
        self.assertEqual(self.client.put('/api/operations',json=self.operation(),auth=self.auth).status_code,403)
    def test_divergent_items_block_calculation(self):
        o=self.operation();o['items'][0]['total']='4000'
        r=self.client.post('/api/calculate',json=o,auth=self.auth,headers=self.headers)
        self.assertEqual(r.json()['status'],'PENDENTE')
        self.assertIsNone(r.json()['result'])
    def test_shared_record_and_conflict(self):
        o=self.operation();o['hash']='a'*64
        r=self.client.put('/api/operations',json=o,auth=self.auth,headers=self.headers)
        self.assertEqual(r.status_code,200,r.text)
        saved=r.json()
        records=self.client.get('/api/operations',auth=self.director).json()
        self.assertTrue(any(x['id']==saved['id'] for x in records))
        self.assertEqual(self.client.put('/api/operations',json=o,auth=self.director,headers=self.headers).status_code,409)
        updated=self.client.put('/api/operations',json=saved,auth=self.director,headers=self.headers)
        self.assertEqual(updated.status_code,200,updated.text)
        self.assertEqual(self.client.put('/api/operations',json=saved,auth=self.auth,headers=self.headers).status_code,409)
        self.assertEqual(self.client.get('/api/export',auth=self.auth).status_code,200)
    def test_unviable_cannot_approve(self):
        o=self.operation();o['decision']='Aprovada'
        self.assertEqual(self.client.put('/api/operations',json=o,auth=self.director,headers=self.headers).status_code,400)
