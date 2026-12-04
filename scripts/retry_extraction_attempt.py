#!/usr/bin/env python3
"""Explicitly retry one failed provider observation, never the whole cascade."""
import argparse
import json
import os
from legal.obligations.cache import cached_attempt as run_attempt
from legal.obligations.extract import checksum


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('attempt_id')
    p.add_argument('--execute',action='store_true',help='Authorize one provider call')
    p.add_argument('--force',action='store_true',help='Bypass successful cache entry')
    args=p.parse_args()
    import psycopg
    with psycopg.connect(os.environ.get('LEGAL_DSN') or os.environ['DATABASE_DSN'],autocommit=True) as conn:
        row=conn.execute('SELECT jurisdiction,source_id,source_checksum,provider,status FROM legal_extraction_attempt WHERE attempt_id=%s',(args.attempt_id,)).fetchone()
        if not row or row[4] not in ('TIMEOUT','FAILED','FAILED_VALIDATION','PARTIAL'):
            p.error('attempt not found or not retryable')
        j,s,d,provider,status=row
        table,ident,col=('eu_provision','provision_id','text') if j=='EU' else ('version','id','contenu')
        source=conn.execute(f'SELECT {col} FROM {table} WHERE {ident}=%s',(s,)).fetchone()
        if not source or not source[0] or checksum(source[0])!=d:
            p.error('source revision unavailable')
        if not args.execute:
            print(json.dumps({'status':'WOULD_RETRY','provider':provider,'source_id':s})); return 0
        _,result=run_attempt(conn,jurisdiction=j,source_id=s,source_text=source[0],provider=provider,retry_of=args.attempt_id,force=args.force)
        print(json.dumps(result)); return 0 if result['outcome'] in ('SUCCESS','EMPTY','PARTIAL') else 1

if __name__=='__main__': raise SystemExit(main())
