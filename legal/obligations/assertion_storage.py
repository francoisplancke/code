from collections import Counter
from .reconciliation import rows, canonical
from .assertion_extractor import extract_candidate
from .observation_assertions import project


def build(conn,jurisdiction=None,source_id=None,execute=False,recover=False):
    filters=[]; args=[]
    if jurisdiction: filters.append('o.jurisdiction=%s'); args.append(jurisdiction)
    if source_id: filters.append('coalesce(o.eu_provision_id,o.legi_version_id::text)=%s'); args.append(source_id)
    cs=rows(conn,'''SELECT o.*, coalesce(o.eu_provision_id,o.legi_version_id::text) AS source_id,
      coalesce(e.text,v.contenu) AS source_text,r.provider,r.model,r.pipeline_version,r.prompt_version,r.extractor_kind,
      a.attempt_id AS extraction_attempt_id
      FROM legal_obligation o JOIN legal_obligation_run r USING(run_id)
      LEFT JOIN eu_provision e ON e.provision_id=o.eu_provision_id
      LEFT JOIN version v ON v.id=o.legi_version_id
      LEFT JOIN legal_extraction_attempt a ON a.run_id=o.run_id
      '''+(' WHERE '+' AND '.join(filters) if filters else '')+' ORDER BY o.obligation_id',args)
    by_id={str(c['obligation_id']):c for c in cs}; scopes={(c['jurisdiction'],c['source_id']):c['source_text'] for c in cs}
    counts=Counter(); inserted=0; seen=set(); skipped=0; attempts=0
    def store(row):
        nonlocal inserted
        if row['fingerprint'] in seen: return
        seen.add(row['fingerprint']); counts[row['assertion_kind']]+=1; counts[row['evidence_status']]+=1
        if execute:
            keys=list(row); vals=[canonical(row[k]) if k in ('value','evidence','provenance') else row[k] for k in keys]
            placeholders=['%s::jsonb' if k in ('value','evidence','provenance') else '%s' for k in keys]
            inserted+=conn.execute('INSERT INTO legal_obligation_assertion ('+','.join(keys)+') VALUES ('+','.join(placeholders)+') ON CONFLICT (fingerprint) DO NOTHING',vals).rowcount
    from .assertion_recovery import repair, historical
    recovered=0
    for c in cs:
        for row in extract_candidate(c,c['source_text']):
            store(row)
            if recover:
                fixed=repair(row,c['source_text'])
                if fixed: store(fixed); recovered+=1
    for (j,s),text in sorted(scopes.items()):
        for a in rows(conn,'SELECT * FROM legal_agent_operation_attempt WHERE jurisdiction=%s AND source_id=%s ORDER BY attempt_id',(j,s)):
            attempts+=1; projected=list(project(a,by_id,text))
            if recover and not (a.get('input') or {}).get('lot3'):
                for r in rows(conn,'SELECT * FROM legal_agent_revalidation WHERE attempt_id=%s ORDER BY validator_version,raw_sha256',(a['attempt_id'],)):
                    extra=list(historical(a,r,by_id,text)); projected.extend(extra); recovered+=len(extra)
            if not projected: skipped+=1
            for row in projected: store(row)
    return dict(mode='execute' if execute else 'dry-run',candidates=len(cs),attempts=attempts,attempts_without_assertions=skipped,assertions=len(seen),inserted=inserted,counts=dict(counts),llm_calls=0,recovered=recovered)
