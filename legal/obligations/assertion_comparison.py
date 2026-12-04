"""Conservative lexical comparison; no legal equivalence or majority vote."""
import re, unicodedata
from .specialized import canonical

def normalize(v):
    if isinstance(v,str): return re.sub(r'\s+',' ',unicodedata.normalize('NFC',v).replace('’',"'")).strip().casefold()
    if isinstance(v,list): return [normalize(x) for x in v]
    if isinstance(v,dict): return {k:normalize(x) for k,x in v.items()}
    return v

def overlaps(a,b):
    return any(x['start']<y['end'] and y['start']<x['end'] for x in a['evidence'] for y in b['evidence'] if type(x.get('start')) is int and type(x.get('end')) is int and type(y.get('start')) is int and type(y.get('end')) is int)

def compare(a,b):
    if any(a[k]!=b[k] for k in ('jurisdiction','source_id','source_checksum','obligation_id','dimension')) or not a['obligation_id']: return ['NOT_COMPARABLE']
    if a['assertion_kind']=='OBSERVATION' or b['assertion_kind']=='OBSERVATION': return ['NOT_COMPARABLE']
    x,y=a['value'],b['value']; out=[]
    if a['dimension']=='ACTOR' and isinstance(x,dict) and isinstance(y,dict):
        if not x.get('label') or not y.get('label'): return ['UNRESOLVED']
        if normalize(x['label'])!=normalize(y['label']): return ['VALUE_DIVERGENCE']
        for key,code in [('role','ROLE_DIVERGENCE'),('condition','SCOPE_DIVERGENCE')]:
            if x.get(key) and y.get(key) and normalize(x[key])!=normalize(y[key]): out.append(code)
        if any(not x.get(k) or not y.get(k) for k in ('role','condition')): out.append('UNRESOLVED')
        l,m=a['provenance'].get('group_logic'),b['provenance'].get('group_logic')
        if {l,m}=={'AND','OR'}: out.append('LOGIC_DIVERGENCE')
    if not out:
        out.append('EXACT_AGREEMENT' if canonical(x)==canonical(y) else 'NORMALIZED_AGREEMENT' if canonical(normalize(x))==canonical(normalize(y)) else 'VALUE_DIVERGENCE')
    if a['evidence_status']!='EXACT' or b['evidence_status']!='EXACT': out.append('DOCUMENTARY_UNVERIFIED')
    elif not overlaps(a,b): out.append('EVIDENCE_MISMATCH')
    return out


def compare_v21(a,b):
    if a['dimension']!='ACTOR' or any(a[k]!=b[k] for k in ('jurisdiction','source_id','source_checksum','obligation_id','dimension')) or not a['obligation_id'] or 'OBSERVATION' in (a['assertion_kind'],b['assertion_kind']):
        return compare(a,b),{}
    from .actor_comparability import compare_properties
    codes,fields=compare_properties(a,b)
    if a['evidence_status']!='EXACT' or b['evidence_status']!='EXACT': codes.append('DOCUMENTARY_UNVERIFIED')
    elif not overlaps(a,b): codes.append('EVIDENCE_MISMATCH')
    return codes,fields
