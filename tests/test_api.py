"""Local HTTP integration checks; no network or API keys."""
import os, unittest
os.environ['TRUSTRELAY_DB']=':memory:'
from fastapi.testclient import TestClient
import trustrelay.app as module
from trustrelay.core import Network

class ApiTests(unittest.TestCase):
    def setUp(self):
        self.original=module.db
        module.db=Network(':memory:')
        self.client=TestClient(module.app)
    def tearDown(self):
        module.db.db.close();module.db=self.original
    def test_static_assets(self):
        for path in ('/','/static/style.css','/static/app.js'):
            self.assertEqual(self.client.get(path).status_code,200)
    def test_end_to_end(self):
        r=self.client.post('/api/run',json={})
        self.assertEqual(r.status_code,200);data=r.json()
        self.assertEqual(data['status'],'verified')
        self.assertTrue(data['result']['decision']['winner'])
        for kind in ('impersonation','fake_reviews','bad_work'):
            self.assertTrue(self.client.post('/api/attack/'+kind,json={}).json()['passed'])
        r=self.client.post('/api/recall',json={'run_id':data['id'],'source_id':'fern','new_price':99})
        self.assertEqual(r.status_code,200);self.assertEqual(r.json()['new_run']['result']['decision']['winner']['id'],'orbit')
    def test_secrets_not_exposed(self):
        state=self.client.get('/api/state').json()
        self.assertEqual(len(state['agents']),7)
        self.assertTrue(all('private_key' not in a for a in state['agents']))
    def test_invalid_input_and_cross_origin(self):
        self.assertEqual(self.client.post('/api/run',json={'quantity':0}).status_code,422)
        self.assertEqual(self.client.post('/api/control',json={'paused':True},headers={'Origin':'https://other.example'}).status_code,403)
        self.assertEqual(self.client.post('/api/control',json={'paused':True}).status_code,200)
        self.assertEqual(self.client.post('/api/run',json={}).status_code,400)

if __name__=='__main__':unittest.main()
