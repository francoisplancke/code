"""Local router capability probe; fail closed when token count is unknown."""
import json
from urllib.parse import urlencode,urlsplit
from urllib.request import Request, build_opener
from legal.llm.local_structured import NoRedirect


def probe(cfg,messages):
    if urlsplit(cfg.base_url).scheme!='http' or urlsplit(cfg.base_url).hostname not in ('127.0.0.1','localhost','::1'): raise ValueError('loopback required')
    base=cfg.base_url.rstrip('/').removesuffix('/v1')
    def request(path,payload=None):
        req=Request(base+path,data=None if payload is None else json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
        with build_opener(NoRedirect()).open(req,timeout=min(cfg.timeout,15)) as r: return json.load(r)
    slots=request('/slots?'+urlencode({'model':cfg.model}))
    ctx=min(s['n_ctx'] for s in slots)
    rendered=request('/apply-template',{'model':cfg.model,'messages':messages,'add_generation_prompt':True})['prompt']
    tokens=request('/tokenize',{'model':cfg.model,'content':rendered,'add_special':False})['tokens']
    if not isinstance(ctx,int) or ctx<=0 or not isinstance(tokens,list) or not tokens: raise ValueError('invalid token budget')
    return {'context':ctx,'input_tokens':len(tokens)}
