#!/usr/bin/env python3
"""R7.6.6 — échantillonnage, extraction bornée et comparaison hors ligne."""
import argparse
import json
import os
from pathlib import Path

from legal.llm.benchmark_transport import configuration
from legal.obligations import extraction_benchmark as bench
from legal.obligations.extraction_queue import run_queue
from legal.obligations.reconciliation import canonical


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prepare = commands.add_parser('prepare')
    prepare.add_argument('--seed', default='r766-v1')
    prepare.add_argument('--per-side', type=int, default=150)
    prepare.add_argument('--benchmark-per-side', type=int, default=30)
    prepare.add_argument('--pins', type=Path)
    run = commands.add_parser('run')
    run.add_argument('--provider', choices=('local', 'qwen'), required=True)
    run.add_argument('--limit', type=int, default=10)
    run.add_argument('--max-tokens', type=int, default=2048)
    run.add_argument('--execute', action='store_true')
    run.add_argument('--allow-paid', action='store_true')
    queue = commands.add_parser('queue', help='Reprendre ou remplir la file UE–FR du modèle local')
    queue.add_argument('--limit', type=int, default=30)
    queue.add_argument('--max-tokens', type=int, default=2048)
    queue.add_argument('--execute', action='store_true')
    queue.add_argument('--continuous', action='store_true',
                       help='Enchaîner les lots jusqu’à épuisement ou arrêt')
    replay = commands.add_parser('replay')
    replay.add_argument('--policy', choices=bench.POLICIES, required=True)
    replay.add_argument('--execute', action='store_true')
    export = commands.add_parser('benchmark')
    export.add_argument('--part', choices=('blind', 'key'), default='blind')
    score = commands.add_parser('score')
    score.add_argument('--judgments', type=Path, required=True)
    for command in (prepare, run, replay, export, score):
        command.add_argument('--cohort', required=True)
    args = parser.parse_args()
    if args.command == 'prepare' and not 1 <= args.benchmark_per_side <= args.per_side <= 1000:
        parser.error('Effectifs requis: 1 <= benchmark-per-side <= per-side <= 1000')
    if args.command in ('run', 'queue'):
        if not (1 <= args.limit <= 300 and 128 <= args.max_tokens <= 4096):
            parser.error('Limite 1..300, max-tokens 128..4096')
        if args.command == 'run' and args.provider == 'qwen' and args.execute and not args.allow_paid:
            parser.error('--allow-paid requis pour Qwen')
    if args.command == 'queue' and args.continuous and not args.execute:
        parser.error('--continuous nécessite --execute')
    dsn = os.getenv('DATABASE_DSN') or os.getenv('LEGAL_DSN')
    if not dsn:
        parser.error('DATABASE_DSN ou LEGAL_DSN requis')

    import psycopg
    try:
        with psycopg.connect(dsn, autocommit=True) as conn:
            if args.command == 'queue':
                while True:
                    result = run_queue(conn, args.limit, args.max_tokens, args.execute)
                    if (not args.continuous or result['stop_requested'] or not result['outcomes']
                            or result['outcomes'][-1]['outcome'] in ('TIMEOUT', 'FAILED')):
                        break
                    print(canonical(result), flush=True)
            elif args.command == 'prepare':
                pins = json.loads(args.pins.read_text(encoding='utf-8')) if args.pins else []
                result = bench.prepare(conn, args.cohort, args.seed, args.per_side,
                                       args.benchmark_per_side, pins)
            else:
                if not conn.execute('SELECT 1 FROM legal_extraction_cohort WHERE cohort_id=%s',
                                    (args.cohort,)).fetchone():
                    raise ValueError('Cohorte inconnue')
                if args.command == 'run':
                    plan = bench.planned(conn, args.cohort, args.provider, args.limit, args.provider == 'qwen')
                    result = {'planned': [{k: item[k] for k in ('jurisdiction', 'source_id', 'stratum')}
                                          for item in plan], 'execute': args.execute}
                    if args.execute and plan:
                        config = configuration(args.provider)
                        bench.bind_configuration(conn, args.cohort, config, args.max_tokens)
                        outcomes = []
                        for item in plan:
                            outcome = bench.execute_item(conn, item, config, args.max_tokens)
                            outcomes.append(outcome)
                            if outcome['outcome'] in ('TIMEOUT', 'FAILED'):
                                break
                        result['outcomes'] = outcomes
                elif args.command == 'replay':
                    with conn.transaction():
                        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ'
                                     + ('' if args.execute else ' READ ONLY'))
                        result = bench.replay(conn, args.cohort, args.policy, args.execute)
                else:
                    benchmark = bench.benchmark(conn, args.cohort)
                    if args.command == 'score':
                        judgments = json.loads(args.judgments.read_text(encoding='utf-8'))
                        result = bench.score(benchmark, judgments)
                    elif args.part == 'blind':
                        result = {k: benchmark[k] for k in ('pairs', 'unpaired_sources')}
                    else:
                        result = benchmark['key']
    except (ValueError, KeyError, TypeError, OSError, psycopg.Error) as error:
        parser.exit(2, f'{error}\n')
    print(canonical(result))


if __name__ == '__main__':
    main()
