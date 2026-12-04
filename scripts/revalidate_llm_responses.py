#!/usr/bin/env python3
"""Offline recovery; never changes original attempts or calls a model."""
import argparse, hashlib, json, os
from legal.obligations.recovery import recover, VERSION

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--scope',choices=['all','actor','reconciliation'],default='all')
    mode=p.add_mutually_exclusive_group(); mode.add_argument('--execute',action='store_true'); mode.add_argument('--dry-run',action='store_true')
    a=p.parse_args()
    import psycopg
    from psycopg.rows import dict_row
    with psycopg.connect(os.getenv('LEGAL_DSN') or os.getenv('DATABASE_DSN'),autocommit=True,row_factory=dict_row) as conn:
        for scope,table in [('actor','legal_actor_proposal'),('reconciliation','legal_reconciliation_attempt')]:
            if a.scope not in ('all',scope): continue
            for row in conn.execute(f"SELECT attempt_id,input,raw_response FROM {table} WHERE raw_response IS NOT NULL AND status IN ('FAILED_VALIDATION','RECEIVED') ORDER BY attempt_id").fetchall():
                raw=row['raw_response']; result=recover(raw,row['input'],scope)
                if a.execute:
                    conn.execute('INSERT INTO legal_llm_revalidation(scope,attempt_id,validator_version,raw_sha256,status,result) VALUES (%s,%s,%s,%s,%s,%s::jsonb) ON CONFLICT DO NOTHING',(scope,row['attempt_id'],VERSION,hashlib.sha256(raw.encode()).hexdigest(),result['status'],json.dumps(result,ensure_ascii=False)))
                print(json.dumps({'scope':scope,'attempt_id':str(row['attempt_id']),**result},ensure_ascii=False))
if __name__=='__main__': main()
