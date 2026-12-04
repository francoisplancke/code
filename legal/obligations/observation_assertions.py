"""Only explicit structured observations; never parse free prose as legal facts."""
from .assertion_provenance import assertion, verify
from .assertion_schema import FIELDS
from .specialized import SPECS, digest


def project(a, candidates, text):
    t=a.get('input') or {}; r=a.get('result') or {}; op=a['operation']
    if not t.get('lot3') or op not in SPECS or a['status'] not in ('SUCCESS','PARTIAL','FAILED_VALIDATION','TRUNCATED'):
        return
    if any(t.get(k)!=a[k] for k in ('jurisdiction','source_id','source_checksum','operation')) or t.get('text')!=text:
        return
    if verify(text,a['source_checksum'],[])=='STALE_SOURCE': return
    cs=t.get('candidates',[]); ids=[str(c['obligation_id']) for c in cs]
    for old, uid in zip(cs,ids):
        current=candidates.get(uid)
        if not current or any(current[k]!=a[k] for k in ('jurisdiction','source_id','source_checksum')): return
        if digest({k:old.get(k) for k in (*FIELDS,'source_excerpt','span_start','span_end')}) != digest({k:current.get(k) for k in (*FIELDS,'source_excerpt','span_start','span_end')}): return
    key=SPECS[op][0]; metadata=a.get('metadata') or {}
    base=dict(origin='legal_agent_operation_attempt',attempt_id=str(a['attempt_id']),provider=t.get('provider','local'),requested_model=t.get('model'),resolved_model=metadata.get('model'),operation=op,attempt_status=a['status'],ontology_version=t.get('ontology_version'),candidate_ids=ids,attempt_fingerprint=a.get('fingerprint'))
    for section in ('accepted','partial'):
        for index,x in enumerate((r.get(section) or {}).get(key,[])):
            if x.get('source_checksum')!=a['source_checksum']: continue
            proof=x.get('evidence',[])
            if verify(text,a['source_checksum'],proof)!='EXACT': continue
            uid=None
            if op in ('ACTOR_RESOLUTION','CANDIDATE_REVIEW','CONDITION_CHECK'):
                if len(ids)!=1 or x.get('obligation_id')!=ids[0]: continue
                uid=ids[0]
            if op=='PAIR_RELATION' and (len(ids)!=2 or x.get('obligation_ids')!=ids): continue
            provenance=dict(base,section=section,item_index=index,group_logic=r.get('logic'))
            value={k:v for k,v in x.items() if k not in ('evidence','source_checksum','semantic_review_required')}
            dimension={'ACTOR_RESOLUTION':'ACTOR','GAP_DETECTION':'GAP_ACTION','REFERENCE_RESOLUTION':'REFERENCE_REQUEST'}.get(op,op)
            kind='PROPOSED' if op in ('ACTOR_RESOLUTION','GAP_DETECTION') else 'OBSERVATION'
            yield assertion(a,uid,dimension,value,kind,proof,provenance,text)
