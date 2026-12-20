"""Single-request transport. The caller archives the body before parsing it."""
from dataclasses import replace
import json
import os
import re
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler, Request

from .local_structured import NoRedirect
from .providers import LLMConfig, _provider_config

QWEN_MODEL = 'qwen3.7-flash'
QWEN_DEFAULT_URL = 'https://dashscope-intl.aliyuncs.com/compatible-mode/v1'
QWEN_HOST = re.compile(r'(?:[a-z0-9-]+\.)?(?:dashscope(?:-intl)?\.aliyuncs\.com)|[a-z0-9-]+\.[a-z0-9-]+\.maas\.aliyuncs\.com')


def configuration(provider):
    if provider == 'qwen':
        key = os.getenv('QWEN_API_KEY')
        if not key:
            raise ValueError('QWEN_API_KEY requis')
        base_url = (os.getenv('LEGAL_LLM_QWEN_URL') or QWEN_DEFAULT_URL).rstrip('/')
        url = urlsplit(base_url)
        if (url.scheme != 'https' or not QWEN_HOST.fullmatch(url.hostname or '')
                or url.path != '/compatible-mode/v1' or url.username is not None
                or url.password is not None or url.query or url.fragment or url.port not in (None, 443)):
            raise ValueError('LEGAL_LLM_QWEN_URL doit cibler un endpoint HTTPS Alibaba Model Studio')
        return LLMConfig('qwen', QWEN_MODEL, base_url, key)
    config = _provider_config('local')
    url = urlsplit(config.base_url)
    if (url.scheme not in ('http', 'https') or not url.hostname
            or url.username is not None or url.password is not None
            or url.query or url.fragment):
        raise ValueError('Le benchmark local attend une URL HTTP(S) sans identifiants, requête ni fragment')
    if (url.hostname not in ('localhost', '127.0.0.1', '::1')
            and not os.getenv('LEGAL_LLM_LOCAL_URL')):
        raise ValueError('Renseigner LEGAL_LLM_LOCAL_URL pour utiliser un serveur local hors loopback')
    return replace(config, base_url=config.base_url.rstrip('/'))


def request_body(config, messages, cap):
    return dict(model=config.model, messages=messages, temperature=0, max_tokens=cap)


def send(config, payload):
    headers = {'Content-Type': 'application/json'}
    if config.api_key:
        headers['Authorization'] = f'Bearer {config.api_key}'
    request = Request(f'{config.base_url}/chat/completions',
                      data=json.dumps(payload).encode('utf-8'), headers=headers, method='POST')
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=config.timeout) as response:
            return response.status, response.read().decode('utf-8', errors='replace')
    except HTTPError as error:
        with error:
            return error.code, error.read().decode('utf-8', errors='replace')


def parse_body(body):
    data = json.loads(body)
    choice = data['choices'][0]
    content = choice['message'].get('content')
    metadata = {k: data.get(k) for k in ('id', 'model', 'provider', 'usage')}
    metadata['finish_reason'] = choice.get('finish_reason')
    return content if isinstance(content, str) else None, metadata
