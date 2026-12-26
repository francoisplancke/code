#!/usr/bin/env python3
"""Pull cohort snapshots through a local SSH tunnel and index imported candidates."""
import argparse
import json
import os
from urllib.parse import quote, urlsplit
from urllib.request import build_opener, ProxyHandler

import psycopg

from legal.llm.local_structured import NoRedirect
from legal.obligations.cohort_sync import FORMAT, import_snapshot
from legal.obligations.reconciliation import canonical
from scripts.index_obligations import index_batch

MAX_RESPONSE_BYTES = 64 * 1024 * 1024


def loopback_url(value):
    parsed = urlsplit(value)
    if (parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1', 'localhost', '::1')
            or parsed.username is not None or parsed.password is not None
            or parsed.path not in ('', '/') or parsed.query or parsed.fragment):
        raise argparse.ArgumentTypeError('URL HTTP locale du tunnel SSH attendue')
    return value.rstrip('/')


def get_json(opener, base_url, path):
    with opener.open(base_url + path, timeout=60) as response:
        payload = response.read(MAX_RESPONSE_BYTES + 1)
    if len(payload) > MAX_RESPONSE_BYTES:
        raise ValueError('Réponse de l’API trop volumineuse')
    return json.loads(payload)


def index_pending(conn, origin):
    receipts = conn.execute("""
        SELECT cohort_id,fingerprint FROM legal_cohort_import
        WHERE origin=%s AND indexed_at IS NULL
    """, (origin,)).fetchall()
    if not receipts:
        return None
    last = ''
    total = 0
    while True:
        with conn.transaction():
            last, count = index_batch(conn, last, 250)
        total += count
        if count < 250:
            break
    with conn.transaction(), conn.cursor() as cur:
        cur.executemany("""
            UPDATE legal_cohort_import SET indexed_at=now()
            WHERE origin=%s AND cohort_id=%s AND fingerprint=%s AND indexed_at IS NULL
        """, [(origin, cohort, fingerprint) for cohort, fingerprint in receipts])
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', type=loopback_url, default='http://127.0.0.1:5501')
    parser.add_argument('--origin', required=True, help='Identifiant stable de la machine d’extraction')
    parser.add_argument('--cohort', action='append', help='Limiter à cette cohorte, option répétable')
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    dsn = os.getenv('DATABASE_DSN') or os.getenv('LEGAL_DSN')
    if not dsn:
        parser.error('DATABASE_DSN ou LEGAL_DSN doit cibler la base de destination')
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        listing = get_json(opener, args.url, '/api/v1/cohorts')
        if listing['format'] != FORMAT:
            raise ValueError('Version d’API incompatible')
        cohorts = {item['cohort_id']: item for item in listing['cohorts']}
        missing = set(args.cohort or ()) - cohorts.keys()
        if missing:
            raise ValueError('Cohortes introuvables: ' + ', '.join(sorted(missing)))
        errors = 0
        with psycopg.connect(dsn, autocommit=True) as conn:
            for cohort in args.cohort or list(cohorts):
                item = cohorts[cohort]
                if conn.execute("""
                    SELECT 1 FROM legal_cohort_import WHERE origin=%s AND cohort_id=%s AND fingerprint=%s
                """, (args.origin, cohort, item['fingerprint'])).fetchone():
                    print(canonical(dict(cohort=cohort, status='ALREADY_IMPORTED')), flush=True)
                    continue
                try:
                    snapshot = get_json(opener, args.url, '/api/v1/cohorts/' + quote(cohort, safe='') + '/obligations')
                    result = import_snapshot(conn, args.origin, cohort, snapshot, args.execute)
                    print(canonical(dict(cohort=cohort, status='IMPORTED' if args.execute else 'PREVIEW', **result)),
                          flush=True)
                except (ValueError, KeyError, TypeError, OSError, psycopg.Error) as error:
                    errors += 1
                    print(canonical(dict(cohort=cohort, status='FAILED', error=str(error))), flush=True)
            if args.execute:
                total = index_pending(conn, args.origin)
                if total is not None:
                    print(canonical(dict(status='INDEXED', scanned=total)))
    except (ValueError, KeyError, TypeError, OSError, psycopg.Error) as error:
        parser.exit(2, f'{error}\n')
    return 2 if errors else 0


if __name__ == '__main__':
    raise SystemExit(main())
