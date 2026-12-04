#!/usr/bin/env python3
"""Local-only, dry-run by default; limit counts uncached tasks."""
import argparse, os, json
from legal.obligations.reconciliation import snapshot, Ontology
from legal.obligations.specialized import plan, historical, SPECS
from legal.obligations.constrained_runner import run
from legal.llm.providers import _provider_config

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--jurisdiction',required=True,choices=['EU','FR']); p.add_argument('--source-id',required=True); p.add_argument('--operation',choices=list(SPECS)); p.add_argument('--limit',type=int,default=10); p.add_argument('--execute',action='store_true'); p.add_argument('--reuse-historical-reviews',action='store_true'); p.add_argument('--correct',action='store_true',help='one distinct corrective strategy for cached validation failures'); a=p.parse_args()
    if not 1<=a.limit<=1000: p.error('limit 1..1000')
    import psycopg
    cfg=_provider_config('local')
    with psycopg.connect(os.getenv('DATABASE_DSN') or os.getenv('LEGAL_DSN'),autocommit=True) as conn:
        ontology=Ontology.load(conn); data=snapshot(conn,a.jurisdiction,a.source_id,ontology); tasks,hints=plan(data,historical(conn,data),a.reuse_historical_reviews)
        done=0; counts={}
        for task in tasks:
            if a.operation and task['operation']!=a.operation: continue
            if done>=a.limit: break
            r=run(conn,task,cfg,a.execute,ontology=ontology); 
            if a.correct and r['cache_hit'] and r['status'] in ('PARTIAL','FAILED_VALIDATION','TRUNCATED'):
                old=conn.execute('SELECT result FROM legal_agent_operation_attempt WHERE attempt_id=%s',(r['attempt_id'],)).fetchone()[0] or {}
                correction={'errors':old.get('errors',[]),'instruction':'Réexamine indépendamment; corrige les champs signalés sans inventer de preuve.'}
                r=run(conn,task,cfg,a.execute,ontology=ontology,correction=correction)
            counts[r['status']]=counts.get(r['status'],0)+1
            print(json.dumps({'operation':task['operation'],'candidates':[c['id'] for c in task['candidates']],**r},ensure_ascii=False))
            if not r['cache_hit']: done+=1
            if r['status'] in ('PROBE_ERROR','TIMEOUT','HTTP_ERROR','FAILED'): break
        print(json.dumps({'summary':counts,'planned':len(tasks),'historical_reused':hints,'mode':'execute' if a.execute else 'dry-run'},ensure_ascii=False))
if __name__=='__main__': main()
