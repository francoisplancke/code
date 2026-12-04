#!/usr/bin/env python3
import argparse, json, os
from legal.obligations.knowledge import export_bundle

def main():
    p=argparse.ArgumentParser(description='Export extraction observations, no LLM calls')
    p.add_argument('--output',required=True); p.add_argument('--jurisdiction',choices=['EU','FR']); p.add_argument('--source-id',action='append',default=[])
    a=p.parse_args()
    import psycopg
    with psycopg.connect(os.environ.get('LEGAL_DSN') or os.environ['DATABASE_DSN'],autocommit=True) as conn:
        print(json.dumps(export_bundle(conn,a.output,a.jurisdiction,a.source_id)))
if __name__=='__main__': main()
