"""v4.2: strict source identity rather than document reference guessing."""
import unittest
from trustrelay.agents.analyst import batch_extract
from trustrelay.demo import DOCUMENTS, QUOTES


class SourceIdBindingTests(unittest.TestCase):
    def test_schema_and_prompt_explicitly_bind_source_ids(self):
        def provider(prompt, schema, validate):
            self.assertEqual(schema['properties']['quotes']['items']['properties']['id']['enum'], sorted(DOCUMENTS))
            self.assertIn('Never use the document\'s quote reference', prompt)
            self.assertIn('Each must appear exactly once', prompt)
            for source in DOCUMENTS:
                self.assertIn('SOURCE ID: ' + source, prompt)
            raw = {'quotes': QUOTES}
            validate(raw)
            return raw, {'provider': 'fixture'}
        data, _ = batch_extract(DOCUMENTS, provider)
        self.assertEqual(data, {q['id']: q for q in QUOTES})

    def test_correct_numbers_with_wrong_ids_are_still_rejected(self):
        by_id = {'fern': 'FW-113', 'orbit': 'ORB-20', 'studio': 'SN-95', 'pixel': 'Pixel Press'}
        def provider(prompt, schema, validate):
            raw = {'quotes': [dict(q, id=by_id[q['id']]) for q in QUOTES]}
            validate(raw)
            return raw, {'provider': 'fixture'}
        with self.assertRaisesRegex(ValueError, 'Wrong source IDs'):
            batch_extract(DOCUMENTS, provider)

if __name__ == '__main__':
    unittest.main()
