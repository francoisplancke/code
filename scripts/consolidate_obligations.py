#!/usr/bin/env python3
"""Rebuild candidate provenance/grouping without any LLM calls."""
import argparse
import json
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from legal.obligations.consolidation import consolidate_source


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--jurisdiction',choices=('EU','FR'))
    p.add_argument('--source-id',help='Only this source (requires --jurisdiction)')
    p.add_argument('--limit',type=int,default=500)
    args=p.parse_args(argv)
    if args.source_id and not args.jurisdiction: p.error('--source-id requires --jurisdiction')
    if args.limit<1: p.error('--limit must be positive')
    dsn=os.getenv('LEGAL_DSN') or os.getenv('DATABASE_DSN')
    if not dsn: p.error('LEGAL_DSN or DATABASE_DSN required')
    import psycopg
    from psycopg.rows import dict_row
    with psycopg.connect(dsn) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''SELECT DISTINCT o.jurisdiction,
                COALESCE(o.eu_provision_id,o.legi_version_id::text) AS source_id,
                o.source_checksum
                FROM legal_obligation o JOIN legal_obligation_run r ON r.run_id=o.run_id
                WHERE r.status='SUCCEEDED'
                  AND (%s::text IS NULL OR o.jurisdiction=%s)
                  AND (%s::text IS NULL OR COALESCE(o.eu_provision_id,o.legi_version_id::text)=%s)
                ORDER BY o.jurisdiction,source_id,o.source_checksum LIMIT %s''',
                (args.jurisdiction,args.jurisdiction,args.source_id,args.source_id,args.limit))
            sources=cur.fetchall()
        for source in sources:
            result=consolidate_source(conn,source['jurisdiction'],source['source_id'],source['source_checksum'])
            print(json.dumps({'jurisdiction':source['jurisdiction'],**result}),flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
