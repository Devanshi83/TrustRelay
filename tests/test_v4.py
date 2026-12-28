"""Release 4 regressions: accountability, attack validity, source provenance, persistence."""
import json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import httpx
from trustrelay.core import Network, digest
from trustrelay.demo import DEFAULT_TASK, QUOTES, DOCUMENTS, revise_document
from trustrelay.agents.analyst import parse_document
from trustrelay import providers

class V4Tests(unittest.TestCase):
    def setUp(self):
        self.n=Network(':memory:')
    def tearDown(self):
        self.n.worker.shutdown(wait=True)
        self.n.db.close()
    def test_reputation_blames_coordinator_not_correct_auditor(self):
        original=self.n.choose
        def wrong(task,quotes):
            result=original(task,quotes)
            result['savings']+=1
            return result
        with patch.object(self.n,'choose',side_effect=wrong):
            r=self.n.run(DEFAULT_TASK)
        self.assertEqual(r['status'],'failed')
        self.assertEqual(self.n.score('relay')['failures'],1)
        self.assertEqual(self.n.score('iris')['failures'],0)
        self.assertEqual(self.n.score('iris')['successes'],1)
        audit=next(a for a in r['artifacts'] if a['kind']=='audit')
        self.assertEqual(audit['status'],'verified')
        self.assertFalse(audit['body']['passed'])
    def test_impersonation_positive_control_real_signature_rejection(self):
        r=self.n.attack('impersonation')
        self.assertTrue(r['passed'])
        self.assertTrue(r['detail']['positive_control'])
        self.assertEqual(r['detail']['error'],'InvalidSignature')
        self.assertEqual(r['detail']['victim_before'],r['detail']['victim_after'])
        self.assertEqual(self.n.runs(),[])
    def test_disabled_victim_cannot_produce_false_positive(self):
        self.n.control(agent='atlas',enabled=False)
        r=self.n.attack('impersonation')
        self.assertTrue(r['passed'])
        self.assertEqual(r['detail']['victim'],'ember')
        self.n.control(agent='ember',enabled=False)
        r=self.n.attack('impersonation')
        self.assertFalse(r['passed'])
        self.assertEqual(r['detail']['result'],'inconclusive')
    def test_unrelated_exception_is_not_success(self):
        with patch.object(self.n,'accept',side_effect=RuntimeError('Unrelated failure')):
            r=self.n.attack('impersonation')
        self.assertFalse(r['passed'])
        self.assertEqual(r['detail']['result'],'inconclusive')
    def test_document_variations_and_amendment(self):
        for q in QUOTES:
            self.assertEqual(parse_document(q['id'],DOCUMENTS[q['id']]),q)
        amended=revise_document(DOCUMENTS['fern'],2,99)
        self.assertEqual(parse_document('fern',amended)['unit_price'],99)
        self.assertEqual(parse_document('fern',revise_document(amended,3,83))['unit_price'],83)
        with self.assertRaises(ValueError):
            parse_document('fern','From: Fern Works\nQuoted rate ₹74')
    def test_source_document_signed_and_revision_retained(self):
        r=self.n.run(DEFAULT_TASK)
        art=next(a for a in r['artifacts'] if a['kind']=='quote' and a['body']['quote']['id']=='fern')
        self.assertEqual(art['body']['source_document'],DOCUMENTS['fern'])
        self.assertEqual(art['body']['source_hash'],digest(DOCUMENTS['fern']))
        self.assertEqual(art['signature']['payload']['body_hash'],digest(art['body']))
        report=self.n.recall(r['id'],'fern',99);fresh=report['new_run']
        self.assertEqual(fresh['result']['decision']['winner']['id'],'orbit')
        self.assertEqual(fresh['recall']['source'],'fern')
        self.assertEqual(fresh['recall']['before']['id'],'fern')
        rows=self.n.rows("SELECT raw_document FROM source_revisions WHERE source_id='fern' ORDER BY revision")
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]['raw_document'],DOCUMENTS['fern'])
        self.assertIn('AMENDMENT 2',rows[1]['raw_document'])
    def test_recall_traverses_rejected_recommendation_to_valid_audit(self):
        initial=self.n.run(DEFAULT_TASK)
        original=self.n.choose
        def wrong(task,quotes):
            r=original(task,quotes);r['savings']+=5;return r
        with patch.object(self.n,'choose',side_effect=wrong):failed=self.n.run(DEFAULT_TASK)
        audit=next(a for a in failed['artifacts'] if a['kind']=='audit')
        self.assertEqual(audit['status'],'verified')
        self.n.recall(initial['id'],'fern',99)
        self.assertEqual(self.n.artifact(audit['id'])['status'],'superseded')
        self.assertEqual(self.n.score('relay')['failures'],1)
    def test_real_receipt_feedback_cannot_mint_credit(self):
        self.n.run(DEFAULT_TASK);r=self.n.attack('fake_reviews')
        self.assertTrue(r['passed'])
        self.assertTrue(r['detail']['valid_receipt_feedback']['credit_unchanged'])
    def test_report_persists_through_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=str(Path(tmp)/'test.sqlite')
            first=Network(db)
            r=first.attack('impersonation');first.worker.shutdown();first.db.close()
            second=Network(db)
            try:
                self.assertEqual(second.attack_reports()['impersonation']['test_id'],r['test_id'])
                self.assertTrue(second.attack_reports()['impersonation']['passed'])
            finally:second.worker.shutdown();second.db.close()
    def test_groq_rate_limit_falls_back_to_gemini(self):
        requests=[]
        def handler(req):
            requests.append(req.url.host)
            if req.url.host=='api.groq.com':
                return httpx.Response(429,json={'error':'synthetic rate limit'})
            return httpx.Response(200,json={'candidates':[{'content':{'parts':[{'text':'{"quotes": []}'}]}}]})
        maker=httpx.Client
        with patch.dict(os.environ,{'GROQ_API_KEY':'synthetic','GEMINI_API_KEY':'synthetic','OLLAMA_URL':''}),patch('trustrelay.providers.httpx.Client',side_effect=lambda **kw:maker(transport=httpx.MockTransport(handler),**kw)):
            obj,meta=providers.extract_json('synthetic request')
        self.assertEqual(meta['provider'],'Gemini')
        self.assertEqual(meta['fallbacks'][0]['status'],429)
        self.assertEqual(requests,['api.groq.com','generativelanguage.googleapis.com'])

if __name__=='__main__':unittest.main()
