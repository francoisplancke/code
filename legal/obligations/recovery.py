"""Offline structural validation. Accepted observations are not legal findings."""
import json
from legal.llm.json_recovery import decode
from . import reconciliation as rec
VERSION='r7.6.3.1-v1'
KEYS=('reviews','relations','actors','gaps','requests')
PLACEHOLDERS={'...', '…','citation exacte du texte','citation exacte du texte principal','obligation potentiellement omise','contexte ou extraction supplémentaire nécessaire'}

def meaningful(v):
    return isinstance(v,str) and bool(v.strip()) and v.strip().casefold() not in PLACEHOLDERS

def recover(raw,data,scope='reconciliation'):
    accepted={k:[] for k in (KEYS if scope=='reconciliation' else ('actors',))}
    errors=[]; missing=[]; mode=None
    try: obj,mode=decode(raw)
    except (ValueError,TypeError,RecursionError) as e:
        return dict(status='FAILED_VALIDATION',accepted=accepted,errors=[{'reason':str(e)}],missing_reviews=[c['id'] for c in data.get('candidates',[])],decode_mode=None)
    text=data['text']; ids={c['id'] for c in data.get('candidates',[])}; codes={c['code'] for c in data.get('concepts',[])}
    def check(k,x):
        if not isinstance(x,dict): return False
        q=x.get('quote'); quote=isinstance(q,str) and meaningful(q) and q in text
        if k=='reviews': return x.get('id') in ids and x.get('status') in ('SUPPORTED','QUESTIONABLE','UNRESOLVED') and meaningful(x.get('reason')) and (quote or (q=='' and x['status']!='SUPPORTED'))
        if k=='relations': return x.get('a') in ids and x.get('b') in ids and x['a']!=x['b'] and x.get('relation') in rec.RELATIONS and meaningful(x.get('reason')) and quote
        if k=='actors': return (scope=='actor' or (x.get('id') in ids and 'code' in x and (x['code'] is None or x['code'] in codes))) and meaningful(x.get('label')) and x['label'] not in rec.ROLES and x.get('role') in rec.ROLES and quote
        if k=='gaps': return meaningful(x.get('action')) and quote
        return meaningful(x.get('reason'))
    for k in accepted:
        items=obj.get(k)
        if not isinstance(items,list): errors.append({'section':k,'reason':'missing or invalid list'}); continue
        for i,x in enumerate(items):
            try: ok=check(k,x)
            except (TypeError,KeyError): ok=False
            if ok: accepted[k].append(x)
            else: errors.append({'section':k,'index':i,'reason':'invalid observation'})
    if scope=='reconciliation':
        counts={i:sum(x['id']==i for x in accepted['reviews']) for i in ids}
        accepted['reviews']=[x for x in accepted['reviews'] if counts[x['id']]==1]
        missing=sorted(i for i,n in counts.items() if n!=1)
    else:
        for k,ok in [('logic',obj.get('logic') in ('AND','OR','UNKNOWN')),('reason',meaningful(obj.get('reason')))]:
            if ok: accepted[k]=obj[k]
            else: errors.append({'section':k,'reason':'invalid value'})
    status='SUCCESS' if not errors and not missing else ('PARTIAL' if any(isinstance(v,list) and v for v in accepted.values()) else 'FAILED_VALIDATION')
    return dict(status=status,accepted=accepted,errors=errors,missing_reviews=missing,decode_mode=mode)
