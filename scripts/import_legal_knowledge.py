#!/usr/bin/env python3
import argparse, json, os
from legal.obligations.knowledge import import_bundle

def main():
    p=argparse.ArgumentParser(description='Strict transactional import; rollback by default')
    p.add_argument('--input',required=True); g=p.add_mutually_exclusive_group(); g.add_argument('--execute',action='store_true'); g.add_argument('--dry-run',action='store_true')
    a=p.parse_args()
    import psycopg
    with psycopg.connect(os.environ.get('LEGAL_DSN') or os.environ['DATABASE_DSN'],autocommit=True) as conn:
        print(json.dumps({'mode':'IMPORT' if a.execute else 'DRY_RUN','counts':import_bundle(conn,a.input,a.execute)}))
if __name__=='__main__': main()
