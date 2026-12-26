#!/usr/bin/env python3
"""Announce cohorts and send only the obligations requested by the destination."""
import argparse
import json
import os
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler, Request

import psycopg

from legal.llm.local_structured import NoRedirect
from legal.obligations.cohort_sync import FORMAT, list_cohorts, read_cohort
from legal.obligations.reconciliation import canonical


def push(conn, post, origin, selected, execute):
    common = dict(format=FORMAT, origin=origin)
    with conn.transaction():
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        conn.execute("SET LOCAL TIME ZONE 'UTC'")
        cohorts = list_cohorts(conn)
    if selected:
        available = {item['cohort_id'] for item in cohorts}
        if set(selected) - available:
            raise ValueError('Cohorte absente de la source')
        cohorts = [item for item in cohorts if item['cohort_id'] in selected]
    requested = post('plan', dict(common, cohorts=cohorts))['requested']
    if set(requested) - {item['cohort_id'] for item in cohorts} or len(requested) != len(set(requested)):
        raise ValueError('Cohortes demandées incohérentes')

    errors = 0
    for cohort in requested:
        try:
            with conn.transaction():
                conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
                conn.execute("SET LOCAL TIME ZONE 'UTC'")
                snapshot = read_cohort(conn, cohort, include_records=True)
            if snapshot is None:
                raise ValueError('Cohorte supprimée depuis la négociation')
            records = {item['obligation_id']: item['record'] for item in snapshot['items']}
            manifest = dict(snapshot, items=[
                {key: value for key, value in item.items() if key != 'record'}
                for item in snapshot['items']
            ])
            missing = post('missing', dict(common, manifest=manifest))['missing']
            result = (post('import', dict(common, manifest=manifest, records={
                ident: records[ident] for ident in missing
            })) if execute else {})
            print(canonical(dict(cohort=cohort, requested=len(missing), **result)), flush=True)
        except (ValueError, KeyError, OSError) as error:
            errors += 1
            print(canonical(dict(cohort=cohort, error=str(error))), flush=True)
    if execute:
        print(canonical(post('index', common)))
    else:
        print(canonical(dict(mode='PREVIEW', requested_cohorts=len(requested))))
    return 2 if errors else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', required=True)
    parser.add_argument('--origin', required=True)
    parser.add_argument('--cohort', action='append')
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    dsn = os.getenv('DATABASE_DSN') or os.getenv('LEGAL_DSN')
    token = os.getenv('LEGAL_SYNC_TOKEN')
    if not dsn or not token:
        parser.error('Connexion PostgreSQL source et LEGAL_SYNC_TOKEN requis')
    parsed = urlsplit(args.url)
    if (parsed.scheme not in ('http', 'https') or not parsed.hostname
            or parsed.username is not None or parsed.password is not None
            or parsed.query or parsed.fragment or parsed.path not in ('', '/')):
        parser.error('URL HTTP(S) du serveur attendue')
    opener = build_opener(ProxyHandler({}), NoRedirect())

    def post(operation, payload):
        request = Request(args.url.rstrip('/') + '/api/v1/sync/' + operation,
                          data=canonical(payload).encode(),
                          headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'},
                          method='POST')
        try:
            with opener.open(request, timeout=600 if operation == 'index' else 60) as response:
                return json.load(response)
        except HTTPError as error:
            with error:
                try:
                    detail = json.loads(error.read(8192)).get('error')
                except ValueError:
                    detail = None
                raise ValueError(f'HTTP {error.code}' + (f' — {detail}' if detail else '')) from error

    try:
        with psycopg.connect(dsn, autocommit=True) as conn:
            return push(conn, post, args.origin, args.cohort, args.execute)
    except (ValueError, KeyError, TypeError, OSError, psycopg.Error) as error:
        parser.exit(2, f'{error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
