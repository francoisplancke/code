"""Local-only transport, explicit output cap, no redirects or provider fallback."""
import json
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def complete(cfg, messages, max_tokens, schema=None):
    u=urlsplit(cfg.base_url)
    if cfg.provider!='local' or u.scheme!='http' or u.hostname not in ('127.0.0.1','localhost','::1') or u.username or u.password:
        raise ValueError('local HTTP loopback required')
    payload=dict(model=cfg.model,messages=messages,temperature=0,max_tokens=max_tokens,response_format={'type':'json_object'})
    if schema is not None:
        payload['response_format']={'type':'json_schema','json_schema':{'name':'legal_observation','strict':True,'schema':schema}}
    req=Request(cfg.base_url.rstrip('/')+'/chat/completions',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
    with build_opener(NoRedirect()).open(req,timeout=cfg.timeout) as r:
        data=json.load(r)
    choice=data['choices'][0]
    raw=choice['message']['content']
    if not isinstance(raw,str): raise ValueError('non-text response')
    return raw, {k:data.get(k) for k in ('usage','system_fingerprint','model')} | {'finish_reason':choice.get('finish_reason')}
