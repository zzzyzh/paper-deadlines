"""Optional OpenAI-compatible Chat Completions model used to read heterogeneous official pages."""
import json
from urllib.parse import urlparse

import httpx

from .config import api_key


def _client(settings, timeout):
    local = urlparse(settings.llm_base_url).hostname in ('localhost', '127.0.0.1', '::1')
    # Do not route a local gateway through a system proxy.
    return httpx.Client(timeout=timeout, trust_env=not local)


def _headers():
    return {'Authorization': 'Bearer ' + (api_key() or 'local')}


def available(settings):
    if not settings.llm_enabled: return False
    try:
        with _client(settings, 5) as c:
            return c.get(settings.llm_base_url + '/models', headers=_headers()).status_code == 200
    except httpx.HTTPError:
        return False


def complete_json(settings, system, user):
    payload = {'model': settings.llm_model, 'stream': False,
               'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}]}
    with _client(settings, 300) as c:
        r = c.post(settings.llm_base_url + '/chat/completions', json=payload, headers=_headers())
    r.raise_for_status()
    text = r.json()['choices'][0]['message']['content'] or ''
    start, end = text.find('{'), text.rfind('}')
    if start < 0 or end < start: raise ValueError('模型没有返回 JSON')
    return json.loads(text[start:end + 1])
