#!/usr/bin/env python3
import argparse, os, hashlib, json
from legal.obligations.constrained import validate, VERSION
from legal.obligations.specialized import canonical

def main():
    p=argparse.ArgumentParser(); p.add_argument('--execute',action='store_true'); a=p.parse_args()
    import psycopg
    from psycopg.rows import dict_row
    counts={}; inserted=0
    with psycopg.connect(os.getenv('DATABASE_DSN') or os.getenv('LEGAL_DSN'),autocommit=True,row_factory=dict_row) as conn:
        for r in conn.execute('SELECT attempt_id,input,raw_response FROM legal_agent_operation_attempt WHERE raw_response IS NOT NULL ORDER BY started_at'):
            t=r['input']; raw=r['raw_response']; result=validate(raw,t,legacy=not t.get('lot3'))
            counts[result['status']]=counts.get(result['status'],0)+1
            if a.execute:
                inserted+=conn.execute('INSERT INTO legal_agent_revalidation(attempt_id,validator_version,raw_sha256,result) VALUES (%s,%s,%s,%s::jsonb) ON CONFLICT DO NOTHING',(r['attempt_id'],VERSION,hashlib.sha256(raw.encode()).hexdigest(),canonical(result))).rowcount
            print(canonical(dict(attempt_id=r['attempt_id'],result=result)))
    print(json.dumps(dict(summary=counts,inserted=inserted,mode='execute' if a.execute else 'dry-run')))
if __name__=='__main__': main()
