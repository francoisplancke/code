#!/usr/bin/env python3
"""R7.5.1.2 offline possible matches: no LLM, no canonical-data changes."""
import argparse
import json
import os
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from legal.obligations.matching import match_source


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--jurisdiction', choices=('EU','FR'))
    p.add_argument('--source-id', help='Requires --jurisdiction')
    p.add_argument('--limit', type=int, default=500)
    p.add_argument('--max-candidates', type=int, default=250)
    p.add_argument('--dry-run', action='store_true', help='List source revisions only; no matching or writes')
    args = p.parse_args(argv)
    if args.source_id and not args.jurisdiction: p.error('--source-id requires --jurisdiction')
    if args.limit < 1 or args.max_candidates < 2: p.error('positive --limit and --max-candidates >= 2 required')
    dsn = os.getenv('LEGAL_DSN') or os.getenv('DATABASE_DSN')
    if not dsn: p.error('LEGAL_DSN or DATABASE_DSN required')
    import psycopg
    from psycopg.rows import dict_row
    with psycopg.connect(dsn) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''SELECT DISTINCT g.jurisdiction,g.source_id,g.source_checksum
                FROM legal_obligation_candidate_group g
                WHERE (%s::text IS NULL OR g.jurisdiction=%s)
                  AND (%s::text IS NULL OR g.source_id=%s)
                ORDER BY g.jurisdiction,g.source_id,g.source_checksum LIMIT %s''',
                (args.jurisdiction,args.jurisdiction,args.source_id,args.source_id,args.limit))
            sources = cur.fetchall()
        for s in sources:
            if args.dry_run:
                result = {'source_id': s['source_id'], 'status': 'DRY_RUN'}
            else:
                try:
                    result = match_source(conn, s['jurisdiction'], s['source_id'], s['source_checksum'],
                                          max_candidates=args.max_candidates)
                except ValueError as exc:
                    result = {'source_id': s['source_id'], 'status': 'SKIPPED', 'reason': str(exc)}
            print(json.dumps({'jurisdiction':s['jurisdiction'],**result}, ensure_ascii=False), flush=True)
    return 0

if __name__ == '__main__': raise SystemExit(main())
