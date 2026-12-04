#!/usr/bin/env python3
import argparse, os
from legal.obligations.reconciliation import rows, canonical
from legal.obligations.assertion_schema import DIMENSIONS

def main():
    p=argparse.ArgumentParser(); p.add_argument('--jurisdiction',choices=['EU','FR']); p.add_argument('--source-id'); p.add_argument('--dimension',choices=sorted(DIMENSIONS)); p.add_argument('--limit',type=int,default=100); a=p.parse_args()
    if not 1<=a.limit<=10000: p.error('limit must be 1..10000')
    import psycopg
    with psycopg.connect(os.getenv('DATABASE_DSN') or os.getenv('LEGAL_DSN')) as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        filters={k:v for k,v in vars(a).items() if k!='limit' and v is not None}
        sql='SELECT * FROM legal_obligation_assertion'+(' WHERE '+' AND '.join(k+'=%s' for k in filters) if filters else '')+' ORDER BY jurisdiction,source_id,obligation_id,dimension,fingerprint LIMIT %s'
        for row in rows(conn,sql,[*filters.values(),a.limit]): print(canonical(row))
if __name__=='__main__': main()
