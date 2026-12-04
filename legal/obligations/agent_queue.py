from .specialized import digest, canonical
from .reconciliation import rows
from .adaptive_policy import build


def prepare(conn,data,policy,execute=False):
    attempts=rows(conn,'SELECT attempt_id,operation,input,status,result,raw_response FROM legal_agent_operation_attempt WHERE jurisdiction=%s AND source_id=%s AND source_checksum=%s ORDER BY started_at,attempt_id',(data['jurisdiction'],data['source_id'],data['source_checksum']))
    diagnostics,jobs=build(data,attempts,policy)
    inserted_d=inserted_j=0
    if execute:
        for d in diagnostics:
            inserted_d+=conn.execute('INSERT INTO legal_agent_semantic_diagnostic(attempt_id,diagnostic_version,fingerprint,risks) VALUES (%s,%s,%s,%s::jsonb) ON CONFLICT DO NOTHING',(d['attempt_id'],d['version'],digest(d['risks']),canonical(d['risks']))).rowcount
        for j in jobs:
            inserted_j+=conn.execute('INSERT INTO legal_agent_queue(fingerprint,jurisdiction,source_id,source_checksum,operation,provider,motive,policy,policy_version,priority,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb) ON CONFLICT DO NOTHING',(j['fingerprint'],data['jurisdiction'],data['source_id'],data['source_checksum'],j['task']['operation'],j['provider'],j['motive'],policy,j['policy_version'],j['priority'],canonical(j))).rowcount
    return diagnostics,jobs,dict(diagnostics=len(diagnostics),planned=len(jobs),inserted_diagnostics=inserted_d,inserted_jobs=inserted_j,mode='execute' if execute else 'dry-run',llm_calls=0)
