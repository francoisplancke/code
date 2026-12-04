"""Additive recovery, without changing historical assertions or attempts."""
import hashlib
from .assertion_provenance import verify
from .observation_assertions import project
from .specialized import digest
from .constrained import VERSION as VALIDATOR

VERSION='r7.6.4-lot2-recovery-v1'

def versioned(row, provenance):
    import uuid
    row=dict(row, provenance=provenance, assertion_version=VERSION)
    row.pop('assertion_id',None); row.pop('fingerprint',None)
    row['fingerprint']=digest(row)
    row['assertion_id']=str(uuid.uuid5(uuid.NAMESPACE_URL,'legal-assertion:'+row['fingerprint']))
    return row

def repair(row,text):
    if row['evidence_status']!='UNVERIFIED' or row['assertion_kind']!='EXTRACTED': return None
    if verify(text,row['source_checksum'],[])=='STALE_SOURCE': return None
    proof=[]
    for e in row['evidence']:
        q=e.get('text')
        if not isinstance(q,str) or not q: return None
        start=text.find(q)
        if start<0 or text.find(q,start+1)>=0: return None
        proof.append(dict(e,start=start,end=start+len(q)))
    if verify(text,row['source_checksum'],proof)!='EXACT': return None
    return versioned(dict(row,evidence=proof,evidence_status='EXACT'),dict(row['provenance'],recovery='UNIQUE_EXACT_QUOTE',supersedes_assertion_id=str(row['assertion_id']),original_evidence=row['evidence']))

def historical(a,r,candidates,text):
    if (a.get('input') or {}).get('lot3') or r['validator_version']!=VALIDATOR: return
    raw=a.get('raw_response')
    if not isinstance(raw,str) or hashlib.sha256(raw.encode()).hexdigest()!=r['raw_sha256']: return
    if r['result'].get('status') not in ('SUCCESS','PARTIAL'): return
    adapted=dict(a,input=dict(a['input'],lot3=True),result=r['result'])
    for row in project(adapted,candidates,text):
        yield versioned(row,dict(row['provenance'],recovery='HISTORICAL_REVALIDATION',validator_version=r['validator_version'],raw_sha256=r['raw_sha256'],revalidated_status=r['result']['status'],revalidation_errors=r['result'].get('errors',[])))
