import unittest
from cryptography.exceptions import InvalidSignature
from trustrelay.core import Network
from trustrelay.demo import DEFAULT_TASK

class EngineTests(unittest.TestCase):
    def setUp(self):self.n=Network(':memory:')
    def tearDown(self):self.n.db.close()
    def task(self):return self.n.run(DEFAULT_TASK)
    def test_three_agents_real_task(self):
        run=self.task(); self.assertEqual(run['status'],'verified')
        self.assertEqual(run['result']['decision']['winner']['supplier'],'Fern Works')
        self.assertEqual(len(set(run['result']['team'])),3)
        self.assertEqual(sum(a['kind']=='quote' for a in run['artifacts']),4)
    def test_impersonation(self):self.assertTrue(self.n.attack('impersonation')['passed'])
    def test_review_farming(self):
        before=self.n.score('mirror');result=self.n.attack('fake_reviews')
        self.assertTrue(result['passed']);self.assertEqual(result['detail']['rejected'],20)
        self.assertEqual(before,self.n.score('mirror'))
    def test_bad_work_reassigned(self):
        result=self.n.attack('bad_work');self.assertTrue(result['passed'])
        self.assertLess(result['after']['estimate'],result['before']['estimate'])
        self.assertNotIn('mirror',result['detail']['replacement_team'])
        self.assertFalse(self.n.agent('mirror')['enabled'])
    def test_recall_reverse_dependencies(self):
        run=self.task();result=self.n.recall(run['id'],'fern',99)
        self.assertEqual(self.n.get_run(run['id'])['status'],'superseded')
        self.assertEqual(result['new_run']['status'],'verified')
        self.assertEqual(result['new_run']['result']['decision']['winner']['supplier'],'Orbit Print')
        self.assertEqual(len(result['preserved']),3)
        self.assertEqual(result['new_run']['result']['new_quotes'],1)
        for aid in result['affected']:self.assertEqual(self.n.artifact(aid)['status'],'superseded')
        for aid in result['preserved']:self.assertEqual(self.n.artifact(aid)['status'],'verified')
    def test_pause_and_resume(self):
        self.n.control(paused=True)
        with self.assertRaises(RuntimeError):self.task()
        self.n.control(paused=False);self.assertEqual(self.task()['status'],'verified')
    def test_replay(self):
        body={'x':1};p,s=self.n.envelope('atlas','test','quote',body,[])
        self.n.accept('atlas','test','quote',body,[],p,s)
        with self.assertRaisesRegex(ValueError,'Replay'):self.n.accept('atlas','test','quote',body,[],p,s)
    def test_tampered_payload(self):
        p,s=self.n.envelope('atlas','test','quote',{'x':1},[])
        with self.assertRaises(ValueError):self.n.accept('atlas','test','quote',{'x':2},[],p,s)
    def test_no_eligible_supplier(self):
        r=self.n.run({**DEFAULT_TASK,'budget':1})
        self.assertEqual(r['status'],'verified');self.assertIsNone(r['result']['decision']['winner'])
    def test_existing_receipt_no_repeated_credit(self):
        self.task();evidence=self.n.score('atlas')['evidence'];self.task()
        self.assertEqual(evidence,self.n.score('atlas')['evidence'])
    def test_old_dependency_rejected(self):
        r=self.task();recalled=self.n.recall(r['id'],'fern',99)
        with self.assertRaisesRegex(ValueError,'Dependency not verified'):
            self.n.receipt('relay',recalled['new_run']['id'],'bad',{'fake':1},[recalled['affected'][0]])
    def test_live_without_key_not_faked(self):
        from unittest.mock import patch
        with patch('trustrelay.core.extract_json',side_effect=RuntimeError('Live inference unavailable')):
            r=self.n.run(DEFAULT_TASK,'live')
        self.assertEqual(r['status'],'failed');self.assertIn('Live inference unavailable',r['result']['error'])

    def test_recall_no_unchanged_revision(self):
        r=self.task()
        with self.assertRaisesRegex(ValueError,'different unit price'):
            self.n.recall(r['id'],'fern',74)
        self.assertEqual(self.n.get_run(r['id'])['status'],'verified')
    def test_bad_work_preserves_operator_control(self):
        self.n.control(agent='mirror',enabled=True)
        self.assertTrue(self.n.attack('bad_work')['passed'])
        self.assertTrue(self.n.agent('mirror')['enabled'])
    def test_recommendation_not_valid_after_failed_audit(self):
        original=self.n.choose
        def tamper(task,quotes):
            d=original(task,quotes)
            d['winner']={**d['winner'],'total':1}
            return d
        from unittest.mock import patch
        with patch.object(self.n,'choose',side_effect=tamper):
            r=self.task()
        self.assertEqual(r['status'],'failed')
        recommendation=next(a for a in r['artifacts'] if a['kind']=='recommendation')
        self.assertEqual(recommendation['status'],'rejected')
        self.assertEqual(self.n.score('relay')['successes'],0)

if __name__=='__main__':unittest.main()
