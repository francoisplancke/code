#!/usr/bin/env python3
"""Build or inspect versioned Lot 3 conclusions."""
import argparse
import json
import os
from pathlib import Path

from legal.obligations.conclusion_storage import inspect, publish
from legal.obligations.reconciliation import canonical


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    build = commands.add_parser('build', help='Simuler ou publier un dossier JSON')
    build.add_argument('--input', type=Path, required=True)
    build.add_argument('--execute', action='store_true')
    read = commands.add_parser('inspect', help='Consulter les révisions et leur fraîcheur')
    read.add_argument('--dossier-id', required=True)
    read.add_argument('--fingerprint')
    read.add_argument('--limit', type=int, default=20)
    args = parser.parse_args()
    dsn = os.getenv('DATABASE_DSN') or os.getenv('LEGAL_DSN')
    if not dsn:
        parser.error('DATABASE_DSN ou LEGAL_DSN requis')
    if args.command == 'inspect' and not 1 <= args.limit <= 100:
        parser.error('--limit doit être compris entre 1 et 100')

    import psycopg
    execute = args.command == 'build' and args.execute
    try:
        if args.command == 'build':
            spec = json.loads(args.input.read_text(encoding='utf-8'))
        # Concurrent writes of the same fingerprint may invalidate a repeatable-read snapshot.
        for attempt in range(3):
            try:
                with psycopg.connect(dsn) as conn:
                    conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ'
                                 + ('' if execute else ' READ ONLY'))
                    if args.command == 'build':
                        result = publish(conn, spec, execute=execute)
                    else:
                        result = inspect(conn, args.dossier_id, args.fingerprint, args.limit)
                break
            except psycopg.errors.SerializationFailure:
                if not execute or attempt == 2:
                    raise
    except (ValueError, KeyError, TypeError, AttributeError, OSError, psycopg.Error) as error:
        parser.exit(2, f'{error}\n')
    print(canonical(result))


if __name__ == '__main__':
    main()
