"""Final demo regressions: live Work Recall provenance and local Host guard."""
import os
import unittest
from unittest.mock import patch

os.environ['TRUSTRELAY_DB']=':memory:'
import trustrelay.app as app_module
from fastapi.testclient import TestClient
from trustrelay.core import Network
from trustrelay.demo import DEFAULT_TASK, QUOTES

class V43Tests(unittest.TestCase):
    def test_live_recall_only_requests_the_changed_document(self):
        n=Network(':memory:')
        calls=[]
        def fake_provider(prompt, schema, validate):
            ids=schema['properties']['quotes']['items']['properties']['id']['enum']
            calls.append((ids,prompt))
            records=[dict(q) for q in QUOTES if q['id'] in ids]
            if 'AMENDMENT 2:' in prompt:
                next(q for q in records if q['id']=='fern')['unit_price']=99
            result={'quotes':records}
            validate(result)
            return result,{'provider':'Mock Groq','model':'test fixture','fallbacks':[]}
        try:
            with patch('trustrelay.core.extract_json',side_effect=fake_provider):
                first=n.run(DEFAULT_TASK,'live')
                self.assertEqual(first['status'],'verified')
                self.assertEqual(first['result']['decision']['winner']['id'],'fern')
                change=n.recall(first['id'],'fern',99)
                repair=change['new_run']
                self.assertEqual(repair['status'],'verified')
                self.assertEqual(repair['result']['decision']['winner']['id'],'orbit')
                self.assertEqual(repair['result']['new_quotes'],1)
                self.assertEqual(repair['result']['reused'],3)
                self.assertEqual(calls[0][0],['fern','orbit','pixel','studio'])
                self.assertEqual(calls[1][0],['fern'])
                self.assertIn('AMENDMENT 2:',calls[1][1])
                self.assertNotIn('SOURCE ID: orbit',calls[1][1])
                source=[a for a in repair['artifacts'] if a['run_id']==repair['id'] and a['kind']=='quote'][0]
                self.assertEqual(source['body']['inference']['provider'],'Mock Groq')
        finally:
            n.worker.shutdown(wait=True)
            n.db.close()

    def test_local_workspace_rejects_unexpected_host(self):
        with patch.dict(os.environ,{'TRUSTRELAY_OPERATOR_TOKEN':''}):
            client=TestClient(app_module.app)
            self.assertEqual(client.get('/api/agents',headers={'Host':'unrelated.invalid'}).status_code,403)
            self.assertEqual(client.get('/api/agents',headers={'Host':'localhost:8000'}).status_code,200)
            self.assertEqual(client.get('/api/agents',headers={'Host':'127.0.0.1:8000'}).status_code,200)

if __name__=='__main__':
    unittest.main()
