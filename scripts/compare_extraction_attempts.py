#!/usr/bin/env python3
"""Read-only comparison of two persisted observations, without provider calls."""
import argparse
import json
import os
from types import SimpleNamespace
from legal.obligations.cascade import compare


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('attempt_a'); p.add_argument('attempt_b')
    args=p.parse_args()
    import psycopg
    with psycopg.connect(os.environ.get('LEGAL_DSN') or os.environ['DATABASE_DSN'],autocommit=True) as conn:
        def load(aid):
            row=conn.execute('SELECT jurisdiction,source_id,source_checksum,status,run_id FROM legal_extraction_attempt WHERE attempt_id=%s',(aid,)).fetchone()
            if not row: p.error('unknown attempt')
            fields=('modality','actor','action','object','deadline','frequency','threshold')
            items=conn.execute('SELECT '+','.join(fields)+' FROM legal_obligation WHERE run_id=%s',(row[4],)).fetchall() if row[4] else []
            return row,[SimpleNamespace(obligation=dict(zip(fields,x))) for x in items]
        a,items_a=load(args.attempt_a); b,items_b=load(args.attempt_b)
        if a[:3]!=b[:3]: p.error('different source revisions')
        print(json.dumps(compare(items_a,items_b,local_valid=a[3] in ('SUCCESS','EMPTY'),reference_valid=b[3] in ('SUCCESS','EMPTY'))))
    return 0

if __name__=='__main__': raise SystemExit(main())
