#!/usr/bin/env python3
"""Dry-run by default; explicit paid-provider opt-in. No original data updates."""
import argparse
import os
import json
from legal.obligations.reconciliation import snapshot,run,Ontology

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--jurisdiction',required=True,choices=['EU','FR']); p.add_argument('--source-id'); p.add_argument('--limit',type=int,default=10); p.add_argument('--provider',choices=['local','deepseek','gemini'],default='local'); p.add_argument('--execute',action='store_true'); p.add_argument('--allow-paid',action='store_true'); p.add_argument('--force',action='store_true'); a=p.parse_args()
    if not 1<=a.limit<=1000: p.error('limit 1..1000')
    if a.execute and a.provider!='local' and not a.allow_paid: p.error('--allow-paid required')
    import psycopg
    with psycopg.connect(os.getenv('LEGAL_DSN') or os.getenv('DATABASE_DSN'),autocommit=True) as conn:
        ontology=Ontology.load(conn)
        fk='eu_provision_id' if a.jurisdiction=='EU' else 'legi_version_id'
        sources=[(a.source_id,)] if a.source_id else conn.execute(f'SELECT {fk}::text FROM legal_obligation WHERE jurisdiction=%s AND {fk} IS NOT NULL GROUP BY {fk} ORDER BY count(*) DESC,{fk}',(a.jurisdiction,)).fetchall()
        done=0
        for (sid,) in sources:
            if done>=a.limit: break
            try: data=snapshot(conn,a.jurisdiction,sid,ontology)
            except ValueError as exc:
                print(json.dumps({'source_id':sid,'status':'DEFERRED','reason':str(exc)})); continue
            result=run(conn,data,a.provider,a.execute,a.force)
            print(json.dumps({'source_id':sid,**result}))
            if not result.get('cache_hit') and not result['status'].startswith('DEFERRED'): done+=1
            if a.provider!='local' and result['status'] in ('FAILED','TIMEOUT'): break
if __name__=='__main__': main()
