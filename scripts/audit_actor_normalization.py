#!/usr/bin/env python3
"""Read-only audit of current candidate actors; no LLM, no migration required."""
import argparse
import os
import json
from collections import Counter
from legal.obligations.actor_ontology import Ontology

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--jurisdiction',choices=['EU','FR'])
    p.add_argument('--examples',type=int,default=20)
    a=p.parse_args()
    if a.examples<0: p.error('examples must be nonnegative')
    dsn=os.getenv('LEGAL_DSN') or os.getenv('DATABASE_DSN')
    if not dsn: p.error('missing DSN')
    import psycopg
    counts=Counter(); examples=Counter()
    with psycopg.connect(dsn) as conn:
        ontology=Ontology.load(conn)
        with conn.cursor(name='actor_audit') as cur:
            cur.execute('SELECT jurisdiction,actor FROM legal_obligation'+(' WHERE jurisdiction=%s' if a.jurisdiction else ''), (a.jurisdiction,) if a.jurisdiction else ())
            for jurisdiction,actor in cur:
                m=ontology.classify(actor,jurisdiction); counts[(jurisdiction,m.status,m.actor_code or '',m.reason)]+=1
                if m.status=='UNRESOLVED': examples[(jurisdiction,actor)]+=1
    print(json.dumps({'version':ontology.version,'counts':[dict(jurisdiction=j,status=s,actor_code=c,diagnostic_code=d,count=n) for (j,s,c,d),n in sorted(counts.items())],'unresolved_examples':[dict(jurisdiction=j,actor=v,count=n) for (j,v),n in examples.most_common(a.examples)]},ensure_ascii=False,indent=2))
if __name__=='__main__': main()
