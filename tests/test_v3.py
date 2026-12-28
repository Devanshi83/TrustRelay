"""Concurrency, assignments, capability and fallback acceptance tests."""
import threading, time, unittest
from unittest.mock import patch
from trustrelay.core import Network
from trustrelay.demo import DEFAULT_TASK
from trustrelay import providers
from fastapi.testclient import TestClient
import trustrelay.app as module

class V3(unittest.TestCase):
    def setUp(self):
        self.previous=module.db;self.n=Network(':memory:');module.db=self.n;self.c=TestClient(module.app)
    def tearDown(self):
        self.n.worker.shutdown(wait=True);self.n.db.close();module.db=self.previous
    def wait(self,rid,statuses=('verified','failed','cancelled')):
        for _ in range(150):
            r=self.c.get('/api/tasks/'+rid).json()
            if r['status'] in statuses:return r
            time.sleep(.02)
        self.fail('task timeout')
    def test_async_launch_and_receipt_assignments(self):
        result=self.c.post('/api/tasks',json={});self.assertEqual(result.status_code,202)
        rid=result.json()['id'];r=self.wait(rid)
        self.assertEqual(r['status'],'verified');self.assertEqual(len(r['assignments']),3)
        assignment_ids={x['id'] for x in r['assignments']}
        self.assertTrue(all(a['signature']['payload']['assignment'] in assignment_ids for a in r['artifacts']))
        self.assertTrue(any(e['kind']=='message' and e['data'].get('to') for e in r['events']))
        self.assertTrue(self.c.get('/api/artifacts/'+r['result']['receipts']['audit']).json()['body']['passed'])
    def test_cancel_mid_model_call(self):
        entered,release=threading.Event(),threading.Event()
        original=self.n.quote_batch
        def blocked(q):
            entered.set();release.wait(3)
            return {x['id']:x for x in q},{'provider':'Mock live model'}
        with patch.object(self.n,'quote_batch',side_effect=blocked):
            rid=self.c.post('/api/tasks',json={'mode':'live'}).json()['id']
            self.assertTrue(entered.wait(2))
            try:
                started=time.monotonic()
                self.assertEqual(self.c.get('/api/tasks/'+rid).json()['status'],'executing')
                response=self.c.post('/api/tasks/'+rid+'/cancel',json={}).json()
                self.assertTrue(response['accepted']);self.assertLess(time.monotonic()-started,1)
            finally:release.set()
            out=self.wait(rid)
        self.assertEqual(out['status'],'cancelled');self.assertNotIn('decision',out['result'])
    def test_pause_resume_cannot_revive_stopped_work(self):
        entered,release=threading.Event(),threading.Event()
        def blocked(q):
            entered.set();release.wait(3)
            return {x['id']:x for x in q},{'provider':'Mock'}
        with patch.object(self.n,'quote_batch',side_effect=blocked):
            rid=self.c.post('/api/tasks',json={'mode':'live'}).json()['id'];self.assertTrue(entered.wait(2))
            try:
                self.assertTrue(self.c.post('/api/control',json={'paused':True}).json()['paused'])
                self.assertFalse(self.c.post('/api/control',json={'paused':False}).json()['paused'])
            finally:release.set()
            self.assertEqual(self.wait(rid)['status'],'cancelled')
    def test_permission_enforced(self):
        self.n.db.execute("UPDATE agents SET permissions='[]' WHERE skill='extract'");self.n.db.commit()
        self.assertEqual(self.n.run(DEFAULT_TASK)['status'],'failed')
    def test_distinct_owner_review_rejected(self):
        x=self.n.attack('fake_reviews');self.assertEqual(x['detail']['different_owner_rejected'],10);self.assertEqual(x['before'],x['after'])
    def test_batch_one_model_call(self):
        def model(prompt,**kw):
            from trustrelay.demo import QUOTES
            data={'quotes':QUOTES};kw['validate'](data);return data,{'provider':'Mock'}
        with patch('trustrelay.core.extract_json',side_effect=model) as mock:
            r=self.n.run(DEFAULT_TASK,'live')
        self.assertEqual(r['status'],'verified');self.assertEqual(mock.call_count,1)
    def test_pending_recommendation_never_verified_after_audit_fail(self):
        orig=self.n.choose
        def bad(task,quotes):
            d=orig(task,quotes);d['savings']=0;return d
        with patch.object(self.n,'choose',side_effect=bad):r=self.n.run(DEFAULT_TASK)
        self.assertEqual(r['status'],'failed')
        self.assertEqual(next(a for a in r['artifacts'] if a['kind']=='recommendation')['status'],'rejected')

if __name__=='__main__':unittest.main()
