#!/usr/bin/env python3
"""R7.5.1.2.1: triage existing possible matches, print JSONL with full citations."""
import argparse
import json
import os
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from legal.obligations.match_qualification import triage


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--jurisdiction', choices=('EU', 'FR'))
    p.add_argument('--source-id', help='Requires --jurisdiction')
    p.add_argument('--limit', type=int, default=500)
    p.add_argument('--dry-run', action='store_true', help='Read-only: print report without writes')
    p.add_argument('--output', help='Optional JSONL report path (otherwise stdout)')
    args = p.parse_args(argv)
    if args.source_id and not args.jurisdiction:
        p.error('--source-id requires --jurisdiction')
    if args.limit < 1:
        p.error('--limit must be positive')
    dsn = os.getenv('LEGAL_DSN') or os.getenv('DATABASE_DSN')
    if not dsn:
        p.error('LEGAL_DSN or DATABASE_DSN required')
    import psycopg
    with psycopg.connect(dsn) as conn:
        rows = triage(conn, args.jurisdiction, args.source_id, args.limit, args.dry_run)
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False, default=str) + '\n')
        print(f'{len(rows)} reviewed suggestions written to {args.output}', file=sys.stderr)
    else:
        for row in rows:
            print(json.dumps(row, ensure_ascii=False, default=str))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
