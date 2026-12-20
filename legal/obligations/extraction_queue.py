"""Fill and resume a local extraction queue using bounded cohort batches."""
from collections import Counter
from itertools import zip_longest
from pathlib import Path
from uuid import uuid4

from legal.llm.benchmark_transport import configuration
from .extraction_benchmark import CORPORA, bind_configuration, execute_item
from .reconciliation import rows

QUEUE_LOCK = 766030
STOP_FILE = Path(__file__).resolve().parents[2] / 'logs' / 'extraction-queue.stop'

UNATTEMPTED = """
    NOT EXISTS (
        SELECT 1 FROM legal_extraction_attempt a
        WHERE a.provider='local' AND a.jurisdiction=s.jurisdiction
          AND a.source_id=s.source_id AND a.source_checksum=s.source_checksum
    )
"""


def pending_batch(conn):
    return conn.execute(f"""
        SELECT c.cohort_id FROM legal_extraction_cohort c
        WHERE c.bulk_queue AND EXISTS (
            SELECT 1 FROM legal_extraction_cohort_source s
            WHERE s.cohort_id=c.cohort_id AND {UNATTEMPTED}
        )
        ORDER BY c.created_at, c.cohort_id LIMIT 1
    """).fetchone()


def pending_sources(conn, cohort, limit):
    return rows(conn, f"""
        SELECT s.* FROM legal_extraction_cohort_source s
        WHERE s.cohort_id=%s AND {UNATTEMPTED}
        ORDER BY s.ordinal LIMIT %s
    """, (cohort, limit))


def new_sources(conn, jurisdiction, limit):
    table, ident, content = CORPORA[jurisdiction]
    return rows(conn, f"""
        SELECT s.jurisdiction, s.source_id, s.source_text, s.source_checksum, s.stratum FROM (
            SELECT %s::text AS jurisdiction, t.{ident}::text AS source_id,
                   t.{content} AS source_text, t.{ident} AS source_order,
                   encode(sha256(convert_to(t.{content}, 'UTF8')), 'hex') AS source_checksum,
                   CASE WHEN length(t.{content})<500 THEN 'short'
                        WHEN length(t.{content})<2000 THEN 'medium' ELSE 'long' END AS stratum
            FROM {table} t
            WHERE length(t.{content}) BETWEEN 1 AND 12000 AND t.{content} !~ '^[[:space:]]*$'
        ) s
        WHERE {UNATTEMPTED}
        ORDER BY s.source_order LIMIT %s
    """, (jurisdiction, limit))


def choose(conn, limit):
    left = new_sources(conn, 'EU', limit)
    right = new_sources(conn, 'FR', limit)
    return [item for pair in zip_longest(left, right) for item in pair if item is not None][:limit]


def save_batch(conn, cohort, plan):
    conn.execute("""
        INSERT INTO legal_extraction_cohort (cohort_id, seed, bulk_queue)
        VALUES (%s, 'bulk-queue-v1', TRUE)
    """, (cohort,))
    with conn.cursor() as cur:
        cur.executemany("""
            INSERT INTO legal_extraction_cohort_source
                (cohort_id,jurisdiction,source_id,source_checksum,source_text,stratum,benchmark,ordinal)
            VALUES (%s,%s,%s,%s,%s,%s,FALSE,%s)
        """, [
            (cohort, item['jurisdiction'], item['source_id'], item['source_checksum'],
             item['source_text'], item['stratum'], ordinal)
            for ordinal, item in enumerate(plan, 1)
        ])


def run_queue(conn, limit, cap, execute):
    if not conn.autocommit:
        raise ValueError('La file exige une connexion autocommit')
    if execute and STOP_FILE.exists():
        return dict(cohort=None, resumed=False, execute=True, planned={}, outcomes=[],
                    stop_requested=True)
    if execute and not conn.execute('SELECT pg_try_advisory_lock(%s)', (QUEUE_LOCK,)).fetchone()[0]:
        raise ValueError('Un worker traite déjà la file UE–FR')
    try:
        config = configuration('local') if execute else None
        with conn.transaction():
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ'
                         + ('' if execute else ' READ ONLY'))
            batch = pending_batch(conn)
            cohort = batch[0] if batch else None
            plan = pending_sources(conn, cohort, limit) if cohort else choose(conn, limit)
            if execute and plan and not cohort:
                cohort = f'bulk-{uuid4().hex}'
                save_batch(conn, cohort, plan)
            if execute and plan:
                bind_configuration(conn, cohort, config, cap)
        result = dict(cohort=cohort, resumed=bool(batch), execute=execute,
                      planned={key: count for key, count in Counter(
                          item['jurisdiction'] for item in plan).items()},
                      outcomes=[])
        if execute:
            for item in plan:
                if STOP_FILE.exists():
                    break
                item['cohort_id'] = cohort
                outcome = execute_item(conn, item, config, cap)
                result['outcomes'].append(outcome)
                if outcome['outcome'] in ('TIMEOUT', 'FAILED'):
                    break
        result['stop_requested'] = execute and STOP_FILE.exists()
        return result
    finally:
        if execute:
            conn.execute('SELECT pg_advisory_unlock(%s)', (QUEUE_LOCK,))
