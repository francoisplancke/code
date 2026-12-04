#!/usr/bin/env python3
import argparse, os
from legal.obligations.reconciliation import snapshot, Ontology, rows, canonical
from legal.obligations.specialized import digest
from legal.obligations.observation_compare import compare, VERSION
from legal.obligations.escalation_policy import secondary
from legal.obligations.usage_accounting import usage

def main(plan_audits=False):
    p=argparse.ArgumentParser(description='Offline comparison and optional secondary audit planning')
    p.add_argument('--jurisdiction',required=True,choices=['EU','FR']); p.add_argument('--source-id',required=True); p.add_argument('--execute',action='store_true'); a=p.parse_args()
    import psycopg
    with psycopg.connect(os.getenv('DATABASE_DSN') or os.getenv('LEGAL_DSN')) as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ'+(' READ ONLY' if not a.execute else ''))
        data=snapshot(conn,a.jurisdiction,a.source_id,Ontology.load(conn))
        attempts=rows(conn,'SELECT * FROM legal_agent_operation_attempt WHERE jurisdiction=%s AND source_id=%s AND source_checksum=%s ORDER BY started_at,attempt_id',(a.jurisdiction,a.source_id,data['source_checksum']))
        reports=compare(data,attempts); jobs=[]; nc=nu=nj=0
        for r in reports:
            if a.execute: nc+=conn.execute('INSERT INTO legal_agent_observation_comparison(fingerprint,jurisdiction,source_id,source_checksum,comparison_version,result) VALUES (%s,%s,%s,%s,%s,%s::jsonb) ON CONFLICT DO NOTHING',(r['fingerprint'],a.jurisdiction,a.source_id,data['source_checksum'],VERSION,canonical(r))).rowcount
            print(canonical(r))
            j=secondary(r) if plan_audits else None
            if j:
                jobs.append(j)
                if a.execute: nj+=conn.execute('INSERT INTO legal_agent_queue(fingerprint,jurisdiction,source_id,source_checksum,operation,provider,motive,policy,policy_version,priority,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb) ON CONFLICT DO NOTHING',(j['fingerprint'],a.jurisdiction,a.source_id,data['source_checksum'],j['task']['operation'],j['provider'],j['motive'],j['policy'],j['policy_version'],j['priority'],canonical(j))).rowcount
                print(canonical({'audit':j['fingerprint'],'priority':j['priority'],'operation':j['task']['operation'],'candidates':[c['id'] for c in j['task']['candidates']],'signals':j['signals']}))
        for attempt in attempts:
            if attempt['status'] in ('RUNNING','RECEIVED'): continue
            u=usage(attempt)
            if a.execute: nu+=conn.execute('INSERT INTO legal_agent_usage_snapshot(attempt_id,accounting_version,fingerprint,usage) VALUES (%s,%s,%s,%s::jsonb) ON CONFLICT DO NOTHING',(attempt['attempt_id'],VERSION,digest(u),canonical(u))).rowcount
        print(canonical(dict(mode='execute' if a.execute else 'dry-run',comparisons=len(reports),planned_audits=len(jobs),inserted_comparisons=nc,inserted_usage=nu,inserted_jobs=nj,llm_calls=0)))
if __name__=='__main__': main()
