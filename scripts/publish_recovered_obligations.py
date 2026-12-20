#!/usr/bin/env python3
"""Export recovered candidates for review and publish recovered candidates."""
import argparse
import json
import os
from pathlib import Path

from legal.obligations.reconciliation import canonical
from legal.obligations.recovered_publication import publish, review_sheet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    export = sub.add_parser('export')
    export.add_argument('--cohort', required=True)
    publication = sub.add_parser('publish')
    publication.add_argument('--input', type=Path, required=True)
    publication.add_argument('--execute', action='store_true')
    exploration = sub.add_parser('explore', help='Publier en lot les candidats récupérés à explorer')
    exploration.add_argument('--cohort', required=True)
    exploration.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    dsn = os.getenv('DATABASE_DSN') or os.getenv('LEGAL_DSN')
    if not dsn:
        parser.error('DATABASE_DSN ou LEGAL_DSN requis')
    import psycopg
    try:
        with psycopg.connect(dsn, autocommit=True) as conn:
            if args.command == 'export':
                with conn.transaction():
                    conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
                    if not conn.execute('SELECT 1 FROM legal_extraction_cohort WHERE cohort_id=%s',
                                        (args.cohort,)).fetchone():
                        raise ValueError('Cohorte inconnue')
                    result = review_sheet(conn, args.cohort)
            elif args.command == 'explore':
                result = publish(conn, {'cohort': args.cohort}, args.execute, exploratory=True)
            else:
                sheet = json.loads(args.input.read_text(encoding='utf-8'))
                result = publish(conn, sheet, args.execute)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, psycopg.Error) as error:
        parser.exit(2, f'{error}\n')
    print(canonical(result))


if __name__ == '__main__':
    main()
