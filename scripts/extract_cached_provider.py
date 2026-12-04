#!/usr/bin/env python3
"""Inspect cache or explicitly authorize a single provider extraction."""
import argparse, json, os
from legal.obligations.cache import cached_attempt

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--jurisdiction',required=True,choices=['EU','FR']); p.add_argument('--source-id',required=True); p.add_argument('--provider',required=True)
    p.add_argument('--execute',action='store_true'); p.add_argument('--force',action='store_true'); a=p.parse_args()
    if a.force and not a.execute: p.error('--force requires --execute')
    import psycopg
    with psycopg.connect(os.environ.get('LEGAL_DSN') or os.environ['DATABASE_DSN'],autocommit=True) as conn:
        t,i,c=('eu_provision','provision_id','text') if a.jurisdiction=='EU' else ('version','id','contenu')
        row=conn.execute(f'SELECT {c} FROM {t} WHERE {i}=%s',(a.source_id,)).fetchone()
        if not row: p.error('unknown source')
        try:
            _,result=cached_attempt(conn,jurisdiction=a.jurisdiction,source_id=a.source_id,source_text=row[0],provider=a.provider,force=a.force,cache_only=not a.execute)
        except LookupError:
            print(json.dumps({'status':'CACHE_MISS','network_calls':0})); return 2
        print(json.dumps(result)); return 0 if result['outcome'] in ('SUCCESS','EMPTY','PARTIAL') else 1
if __name__=='__main__': raise SystemExit(main())
