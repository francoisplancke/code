#!/usr/bin/env python3
import argparse,os
from legal.obligations.reconciliation import rows,canonical

def main():
    p=argparse.ArgumentParser(); p.add_argument('--jurisdiction',required=True,choices=['EU','FR']); p.add_argument('--source-id',required=True); p.add_argument('--limit',type=int,default=100); a=p.parse_args()
    if not 1<=a.limit<=1000: p.error('limit 1..1000')
    import psycopg
    with psycopg.connect(os.getenv('DATABASE_DSN') or os.getenv('LEGAL_DSN')) as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        for r in rows(conn,'SELECT fingerprint,operation,provider,motive,policy,priority,status,source_checksum,payload FROM legal_agent_queue WHERE jurisdiction=%s AND source_id=%s ORDER BY priority DESC,fingerprint LIMIT %s',(a.jurisdiction,a.source_id,a.limit)):
            print(canonical(r))
if __name__=='__main__': main()
