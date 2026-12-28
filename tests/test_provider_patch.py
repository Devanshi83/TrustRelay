"""Regression tests for v4.1 provider compatibility, no external API calls."""
import json
import os
import unittest
from unittest.mock import patch

import httpx

from trustrelay import providers

SCHEMA = {'type': 'object', 'properties': {'result': {'type': 'integer'}},
          'required': ['result'], 'additionalProperties': False}


def validate(obj):
    if obj != {'result': 7}:
        raise ValueError('invalid fixture')


def openai_response(value):
    return httpx.Response(200, json={'choices': [{'finish_reason': 'stop',
                                                  'message': {'content': json.dumps(value)}}]})


class ProviderPatchTests(unittest.TestCase):
    def mocked(self, handler, fn, *, groq='test-key', gemini='test-key'):
        client = httpx.Client
        env = {'GROQ_API_KEY': groq, 'GEMINI_API_KEY': gemini, 'OLLAMA_URL': '',
               'GROQ_MODEL': 'openai/gpt-oss-20b', 'GEMINI_MODEL': 'gemini-3.1-flash-lite'}
        with patch.dict(os.environ, env), patch('trustrelay.providers.httpx.Client',
                side_effect=lambda **kw: client(transport=httpx.MockTransport(handler), **kw)):
            return fn()

    def test_groq_400_retries_with_validated_json_object(self):
        calls = []
        def handler(req):
            payload = json.loads(req.content)
            calls.append(payload)
            if len(calls) == 1:
                return httpx.Response(400, json={'error': {'code': 'json_validate_failed'}})
            return openai_response({'result': 7})
        obj, meta = self.mocked(handler, lambda: providers.extract_json('JSON fixture', SCHEMA, validate))
        self.assertEqual(obj, {'result': 7})
        self.assertEqual(meta['provider'], 'Groq')
        self.assertEqual(meta['fallbacks'][0]['status'], 400)
        self.assertEqual(meta['fallbacks'][0]['reason'], 'json_validate_failed')
        self.assertEqual(calls[0]['response_format']['type'], 'json_schema')
        self.assertEqual(calls[1]['response_format']['type'], 'json_object')
        self.assertEqual(calls[0]['reasoning_effort'], 'low')

    def test_wrong_shape_is_not_accepted_on_retry_gemini_reads_final_parts(self):
        calls = []
        def handler(req):
            calls.append(req.url.host)
            if req.url.host == 'api.groq.com':
                return openai_response({'result': 8})
            config = json.loads(req.content)['generationConfig']
            self.assertEqual(config['responseJsonSchema'], SCHEMA)
            self.assertEqual(config['thinkingConfig']['thinkingLevel'], 'MINIMAL')
            return httpx.Response(200, json={'candidates': [{'finishReason': 'STOP',
                'content': {'parts': [{'thought': True, 'text': 'ignore'},
                                      {'text': '{"result":'}, {'text': '7}'}]}}]})
        obj, meta = self.mocked(handler, lambda: providers.extract_json('JSON fixture', SCHEMA, validate))
        self.assertEqual(obj, {'result': 7})
        self.assertEqual(meta['provider'], 'Gemini')
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(e['reason'] == 'schema_validation_failed' for e in meta['fallbacks']))

    def test_max_tokens_has_safe_diagnostic(self):
        def handler(req):
            return httpx.Response(200, json={'candidates': [{'finishReason': 'MAX_TOKENS'}]})
        with self.assertRaisesRegex(RuntimeError, 'output_limit_reached'):
            self.mocked(handler, lambda: providers.extract_json('JSON fixture', SCHEMA, validate), groq='')

    def test_http_failure_does_not_leak_error_body_or_retry_rate_limit(self):
        calls = []
        def handler(req):
            calls.append(req.url.host)
            return httpx.Response(429, json={'error': {'message': 'test-key', 'code': 'rate_limit_exceeded'}})
        with self.assertRaises(RuntimeError) as caught:
            self.mocked(handler, lambda: providers.extract_json('JSON fixture', SCHEMA, validate), gemini='')
        self.assertNotIn('test-key', str(caught.exception))
        self.assertEqual(calls, ['api.groq.com'])


if __name__ == '__main__':
    unittest.main()
