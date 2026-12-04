"""One explicit remote request, no fallback or redirects."""
import json
from urllib.parse import urlsplit, quote
from urllib.request import Request, build_opener, ProxyHandler
from .local_structured import NoRedirect

def request_spec(cfg, messages, cap, schema):
    u=urlsplit(cfg.base_url)
    hosts={'deepseek':'api.deepseek.com','gemini':'generativelanguage.googleapis.com'}
    if cfg.provider not in hosts or u.scheme!='https' or u.hostname!=hosts[cfg.provider] or u.username or u.password or u.query or u.fragment or u.port not in (None,443) or not cfg.api_key:
        raise ValueError('official HTTPS endpoint and key required')
    if cfg.provider=='deepseek':
        return cfg.base_url+'/chat/completions', {'Authorization':'Bearer '+cfg.api_key}, dict(model=cfg.model,messages=messages,temperature=0,max_tokens=cap,response_format={'type':'json_object'})
    return cfg.base_url+'/models/'+quote(cfg.model,safe='')+':generateContent', {'x-goog-api-key':cfg.api_key}, {'systemInstruction':{'parts':[{'text':m['content']} for m in messages if m['role']=='system']},'contents':[{'role':'user','parts':[{'text':m['content']}]} for m in messages if m['role']=='user'],'generationConfig':{'temperature':0,'maxOutputTokens':cap,'responseMimeType':'application/json','responseJsonSchema':schema}}

def complete(cfg,messages,cap,schema):
    url,headers,payload=request_spec(cfg,messages,cap,schema)
    req=Request(url,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json',**headers})
    with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=cfg.timeout) as r:
        data=json.load(r)
    if cfg.provider=='deepseek':
        c=data['choices'][0]; raw=c['message']['content']; meta={'usage':data.get('usage'),'finish_reason':c.get('finish_reason'),'model':data.get('model')}
    else:
        c=data['candidates'][0]; raw=''.join(p.get('text','') for p in c.get('content',{}).get('parts',[]) if not p.get('thought')); meta={'usage':data.get('usageMetadata'),'finish_reason':c.get('finishReason'),'model':data.get('modelVersion')}
    if not isinstance(raw,str): raise ValueError('non-text response')
    return raw,meta
