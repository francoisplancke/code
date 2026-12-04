from .assertion_comparison import normalize, overlaps
import re

def diagnostics(a, peers, text):
    out=set(); v=a['value']; d=a['dimension']; p=a['provenance']
    if a['evidence_status']!='EXACT' or text is None: out.add('DOCUMENTARY_UNVERIFIED')
    extracted=[b for b in peers if b['assertion_kind']=='EXTRACTED']
    if a['assertion_kind']=='EXTRACTED': out.add('DIMENSION_NOT_ASSESSED')
    if d=='ACTOR' and isinstance(v,dict):
        proof=' '.join(e.get('text','') for e in a['evidence']); n=normalize(proof)
        if extracted and a['evidence_status']=='EXACT' and all(b['evidence_status']=='EXACT' and not overlaps(a,b) for b in extracted): out.add('EVIDENCE_SCOPE_INSUFFICIENT')
        if extracted and a['evidence_status']=='EXACT' and all(b['evidence_status']=='EXACT' and not overlaps(a,b) for b in extracted) and 'est assurée par' in n: out.add('CROSS_OBLIGATION_TRANSFER_RISK')
        if v.get('role')=='RECIPIENT' and 'est assurée par' in n: out.add('ACTOR_ROLE_RISK')
        if p.get('group_logic')=='AND' and ' ou par ' in n: out.add('ACTOR_LOGIC_RISK')
        if 'non affiliés' in n and 'collectivit' in normalize(v.get('label','')) and 'non affiliés' not in normalize(str(v)): out.add('ACTOR_QUALIFIER_LOSS')
        if normalize(v.get('condition')) in ('obligation','permission','prohibition'): out.add('INVALID_CONDITION_VALUE')
    if d=='DEADLINE' and isinstance(v,str) and text:
        n=normalize(v); full=normalize(text); proof=normalize(' '.join(e.get('text','') for e in a['evidence']))
        stripped=lambda s: re.sub(r'\s+',' ',re.sub(r'\bau moins\b|\bmoins\b','',s)).strip()
        if stripped(n) and (n in full or stripped(n) in stripped(full)) and stripped(n) not in stripped(proof): out.add('EVIDENCE_SCOPE_INSUFFICIENT')
        if stripped(n) and stripped(n) in stripped(full) and stripped(n) not in stripped(proof) and 'affich' in proof and 'publi' not in proof: out.add('DEADLINE_TRANSFER_RISK')
        if 'au moins' in proof and 'au moins' not in n: out.add('MINIMUM_QUALIFIER_LOSS')
    return sorted(out)
