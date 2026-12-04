#!/usr/bin/env python3
import argparse, os
from legal.obligations.reconciliation import snapshot, Ontology, canonical
from legal.obligations.agent_queue import prepare
from legal.obligations.adaptive_policy import POLICIES


def main():
    p=argparse.ArgumentParser(description='Offline planning; execute only writes diagnostics and planned jobs.')
    p.add_argument('--jurisdiction',required=True,choices=['EU','FR']); p.add_argument('--source-id',required=True); p.add_argument('--policy',choices=POLICIES,default='LOCAL_ONLY'); p.add_argument('--execute',action='store_true'); a=p.parse_args()
    import psycopg
    with psycopg.connect(os.getenv('DATABASE_DSN') or os.getenv('LEGAL_DSN')) as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ'+(' READ ONLY' if not a.execute else ''))
        data=snapshot(conn,a.jurisdiction,a.source_id,Ontology.load(conn)); ds,js,summary=prepare(conn,data,a.policy,a.execute)
        for d in ds: print(canonical(d))
        for j in js: print(canonical({**{k:v for k,v in j.items() if k!='task'},'operation':j['task']['operation'],'candidates':[c['id'] for c in j['task']['candidates']]}))
    print(canonical(summary))
if __name__=='__main__': main()
