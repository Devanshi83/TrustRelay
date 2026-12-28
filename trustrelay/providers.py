"""Optional bounded live inference with explicit validated fallback."""
import json
import os
from pathlib import Path

import httpx


def load_env():
    path = Path(__file__).resolve().parents[1] / '.env'
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip() and not line.lstrip().startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"\''))


load_env()


def configured():
    return [name for name, key in (
        ('Groq', 'GROQ_API_KEY'), ('Gemini', 'GEMINI_API_KEY'),
        ('Ollama', 'OLLAMA_URL')) if os.getenv(key)]


class InvalidOutput(ValueError):
    """Fixed diagnostic codes; never include arbitrary model content."""


def decode(raw, validate):
    if not isinstance(raw, str) or not raw.strip():
        raise InvalidOutput('empty_output')
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        raise InvalidOutput('invalid_json') from None
    if not isinstance(obj, dict):
        raise InvalidOutput('expected_object')
    if validate:
        try:
            validate(obj)
        except (ValueError, TypeError, KeyError):
            raise InvalidOutput('schema_validation_failed') from None
    return obj


def error_record(name, error, attempt):
    row = {'provider': name, 'status': None, 'error': type(error).__name__, 'attempt': attempt}
    if isinstance(error, InvalidOutput):
        row['reason'] = str(error)
    elif isinstance(error, httpx.HTTPStatusError):
        row['status'] = error.response.status_code
        # Only a fixed vocabulary of provider diagnostics may be recorded.
        try:
            data = error.response.json().get('error', {})
            for code in (data.get('code'), data.get('status'), data.get('type')):
                if code in {'json_validate_failed', 'invalid_request_error', 'model_not_found',
                            'model_decommissioned', 'rate_limit_exceeded', 'invalid_api_key',
                            'INVALID_ARGUMENT', 'PERMISSION_DENIED', 'RESOURCE_EXHAUSTED',
                            'NOT_FOUND', 'UNAVAILABLE', 'UNAUTHENTICATED'}:
                    row['reason'] = code
                    break
        except (ValueError, TypeError, AttributeError):
            pass
    return row


def groq_request(client, model, prompt, schema):
    payload = {
        'model': model,
        'messages': [{'role': 'user', 'content': prompt}],
        'max_completion_tokens': 2048,
        'temperature': 0,
        'response_format': (
            {'type': 'json_schema', 'json_schema': {'name': 'quote_batch', 'strict': True, 'schema': schema}}
            if schema else {'type': 'json_object'}
        ),
    }
    if model.startswith('openai/gpt-oss-'):
        payload['reasoning_effort'] = 'low'
    response = client.post(
        'https://api.groq.com/openai/v1/chat/completions',
        headers={'Authorization': 'Bearer ' + os.environ['GROQ_API_KEY']}, json=payload,
    )
    response.raise_for_status()
    choice = response.json()['choices'][0]
    if choice.get('finish_reason') == 'length':
        raise InvalidOutput('output_limit_reached')
    return choice['message'].get('content')


def gemini_request(client, model, prompt, schema):
    config = {'maxOutputTokens': 2048, 'temperature': 0, 'responseMimeType': 'application/json'}
    if schema:
        config['responseJsonSchema'] = schema
    if model.startswith('gemini-3.1-flash-lite'):
        config['thinkingConfig'] = {'thinkingLevel': 'MINIMAL'}
    response = client.post(
        f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
        headers={'x-goog-api-key': os.environ['GEMINI_API_KEY']},
        json={'contents': [{'parts': [{'text': prompt}]}], 'generationConfig': config},
    )
    response.raise_for_status()
    candidates = response.json().get('candidates') or []
    if not candidates:
        raise InvalidOutput('no_candidate')
    candidate = candidates[0]
    if candidate.get('finishReason') == 'MAX_TOKENS':
        raise InvalidOutput('output_limit_reached')
    parts = candidate.get('content', {}).get('parts') or []
    return ''.join(part.get('text', '') for part in parts if not part.get('thought', False))


def ollama_request(client, model, prompt, schema):
    base = os.environ['OLLAMA_URL'].rstrip('/')
    response = client.post(
        base + '/api/chat',
        json={'model': model, 'messages': [{'role': 'user', 'content': prompt}],
              'stream': False, 'format': schema or 'json',
              'options': {'temperature': 0, 'num_predict': 2048}},
    )
    response.raise_for_status()
    return response.json()['message'].get('content')


def extract_json(prompt: str, schema=None, validate=None):
    errors = []
    for name in configured():
        if name == 'Groq':
            model = os.getenv('GROQ_MODEL', 'openai/gpt-oss-20b')
            request = groq_request
            # Retry plain JSON once if the strict request is incompatible.
            # The identical independent local validator still applies.
            attempts = [('strict_schema', schema), ('json_object', None)] if schema else [('json_object', None)]
        elif name == 'Gemini':
            model = os.getenv('GEMINI_MODEL', 'gemini-3.1-flash-lite')
            request = gemini_request
            attempts = [('structured_json', schema)]
        else:
            model = os.getenv('OLLAMA_MODEL', 'qwen3:4b-instruct')
            request = ollama_request
            attempts = [('structured_json', schema)]
        for index, (attempt, request_schema) in enumerate(attempts):
            try:
                with httpx.Client(timeout=httpx.Timeout(45.0 if name == "Gemini" else 20.0, connect=8.0)) as client:
                    raw = request(client, model, prompt, request_schema)
                obj = decode(raw, validate)
                return obj, {'provider': name, 'model': model, 'fallbacks': errors, 'format': attempt}
            except (httpx.HTTPError, InvalidOutput, ValueError, TypeError, KeyError, IndexError) as error:
                report = error_record(name, error, attempt)
                errors.append(report)
                retry = (
                    name == 'Groq' and index == 0 and len(attempts) == 2
                    and (report['status'] == 400 or isinstance(error, InvalidOutput))
                )
                if not retry:
                    break
    raise RuntimeError('Live inference unavailable: ' + json.dumps(errors))
