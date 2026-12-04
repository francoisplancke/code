#!/usr/bin/env python3
import argparse, os
from decimal import Decimal
from legal.llm.providers import _provider_config
from legal.obligations.agent_worker import process
from legal.obligations.remote_budget import Budget
from legal.obligations.reconciliation import rows,canonical

def main():
    p=argparse.ArgumentParser(); p.add_argument('--provider',choices=['local','deepseek','gemini'],default='local'); p.add_argument('--jurisdiction',required=True,choices=['FR','EU']); p.add_argument('--source-id',required=True); p.add_argument('--min-priority',type=int,default=0); p.add_argument('--limit',type=int,default=3); p.add_argument('--execute',action='store_true'); p.add_argument('--allow-paid',action='store_true'); p.add_argument('--max-calls',type=int); p.add_argument('--max-tokens',type=int); p.add_argument('--max-cost',type=Decimal); p.add_argument('--input-rate',type=Decimal); p.add_argument('--output-rate',type=Decimal); a=p.parse_args()
    if not 1<=a.limit<=1000: p.error('limit 1..1000')
    budget=None
    if a.provider!='local' and a.execute:
        if not a.allow_paid or any(v is None for v in (a.max_calls,a.max_tokens,a.max_cost,a.input_rate,a.output_rate)): p.error('explicit paid authorization and all budget options required')
        budget=Budget(a.max_calls,a.max_tokens,a.max_cost,a.input_rate,a.output_rate)
    cfg=_provider_config(a.provider)
    import psycopg
    with psycopg.connect(os.getenv('DATABASE_DSN') or os.getenv('LEGAL_DSN'),autocommit=True) as conn:
        jobs=rows(conn,"SELECT q.* FROM legal_agent_queue q LEFT JOIN legal_agent_queue_execution e USING(fingerprint) WHERE e.fingerprint IS NULL AND q.status='PLANNED' AND q.provider=%s AND q.jurisdiction=%s AND q.source_id=%s AND q.priority >= %s ORDER BY q.priority DESC,q.fingerprint LIMIT %s",(a.provider,a.jurisdiction,a.source_id,a.min_priority,a.limit))
        for job in jobs:
            r=process(conn,job,cfg,budget,a.execute,a.allow_paid); print(canonical({'fingerprint':job['fingerprint'],**r}),flush=True)
            if r['status'] in ('BUDGET_EXHAUSTED','HTTP_ERROR','FAILED','TIMEOUT','PROBE_ERROR'): break
    print(canonical({'mode':'execute' if a.execute else 'dry-run','reserved_calls':budget.calls if budget else 0,'reserved_tokens':budget.tokens if budget else 0,'reserved_cost':str(budget.cost) if budget else '0'}))
if __name__=='__main__': main()
