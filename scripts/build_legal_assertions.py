#!/usr/bin/env python3
import argparse, os
from legal.obligations.assertion_storage import build
from legal.obligations.reconciliation import canonical

def main():
    p=argparse.ArgumentParser(description='Offline additive assertion projection')
    p.add_argument('--jurisdiction',choices=['EU','FR']); p.add_argument('--source-id'); p.add_argument('--execute',action='store_true'); p.add_argument('--recover',action='store_true'); a=p.parse_args()
    if a.source_id and not a.jurisdiction: p.error('--source-id requires --jurisdiction')
    import psycopg
    with psycopg.connect(os.getenv('DATABASE_DSN') or os.getenv('LEGAL_DSN')) as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ'+(' READ ONLY' if not a.execute else ''))
        result=build(conn,a.jurisdiction,a.source_id,a.execute,a.recover)
    print(canonical(result))
if __name__=='__main__': main()
