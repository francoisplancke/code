#!/usr/bin/env python3
import argparse, os
from legal.obligations.reconciliation import rows,canonical

def main():
    p=argparse.ArgumentParser(); p.add_argument('--jurisdiction',choices=['EU','FR']); p.add_argument('--source-id'); p.add_argument('--dimension'); p.add_argument('--limit',type=int,default=100); p.add_argument('--risks-only',action='store_true'); p.add_argument('--history',action='store_true'); a=p.parse_args()
    if not 1<=a.limit<=10000: p.error('limit must be 1..10000')
    import psycopg
    filters=[]; args=[]
    for k in ('jurisdiction','source_id','dimension'):
        if getattr(a,k): filters.append(k+'=%s'); args.append(getattr(a,k))
    if a.risks_only: filters.append("EXISTS (SELECT 1 FROM jsonb_array_elements(result->'diagnostics') d WHERE jsonb_array_length(d->'codes')>0)")
    with psycopg.connect(os.getenv('DATABASE_DSN') or os.getenv('LEGAL_DSN')) as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        for r in rows(conn,'SELECT * FROM '+('legal_assertion_group' if a.history else 'legal_assertion_group_current')+(' WHERE '+' AND '.join(filters) if filters else '')+' ORDER BY created_at DESC,group_id LIMIT %s',args+[a.limit]): print(canonical(r))
if __name__=='__main__': main()
