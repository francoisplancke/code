"""Read-only cohort snapshots and strict transactional import of their candidates."""
import json

from .extract import checksum
from .extraction_benchmark import CORPORA
from .reconciliation import canonical, rows
from .specialized import digest

FORMAT = 'cohort-obligations-v1'
# Review decisions are local to the receiving catalogue.
PAYLOAD = """
    SELECT m.cohort_id, o.obligation_id,
           jsonb_build_object(
               'obligation', to_jsonb(o) - ARRAY['raw_output','updated_at','review_status'],
               'run', to_jsonb(r)
           ) AS record
    FROM legal_cohort_obligation m
    JOIN legal_obligation o USING (obligation_id)
    JOIN legal_obligation_run r USING (run_id)
"""


def item_digest_sql():
    return "encode(sha256(convert_to(record::text,'UTF8')),'hex')"


def list_cohorts(conn):
    sql = f"""
        WITH payload AS ({PAYLOAD}), hashed AS (
            SELECT cohort_id, obligation_id, {item_digest_sql()} AS sha FROM payload
        )
        SELECT c.cohort_id, count(h.obligation_id) AS count,
               encode(sha256(convert_to(coalesce(string_agg(h.sha,'' ORDER BY h.obligation_id),''),'UTF8')),'hex')
                   AS fingerprint
        FROM legal_extraction_cohort c LEFT JOIN hashed h USING (cohort_id)
        GROUP BY c.cohort_id ORDER BY c.cohort_id
    """
    return rows(conn, sql)


def read_cohort(conn, cohort, include_records):
    if not conn.execute('SELECT 1 FROM legal_extraction_cohort WHERE cohort_id=%s', (cohort,)).fetchone():
        return None
    data = rows(conn, f"""
        WITH payload AS ({PAYLOAD} WHERE m.cohort_id=%s)
        SELECT obligation_id::text, {item_digest_sql()} AS fingerprint,
               record->'obligation'->>'source_checksum' AS source_checksum
               {', record::text AS record' if include_records else ''}
        FROM payload ORDER BY obligation_id
    """, (cohort,))
    return dict(format=FORMAT, cohort_id=cohort, count=len(data),
                fingerprint=checksum(''.join(item['fingerprint'] for item in data)), items=data)


def validate_snapshot(snapshot, cohort):
    if snapshot['format'] != FORMAT or snapshot['cohort_id'] != cohort:
        raise ValueError('Format ou cohorte inattendus')
    items = snapshot['items']
    ids = [item['obligation_id'] for item in items]
    if ids != sorted(set(ids)) or snapshot['count'] != len(items):
        raise ValueError('Manifeste incohérent')
    for item in items:
        if checksum(item['record']) != item['fingerprint']:
            raise ValueError(f"Empreinte invalide: {item['obligation_id']}")
    if checksum(''.join(item['fingerprint'] for item in items)) != snapshot['fingerprint']:
        raise ValueError('Empreinte de cohorte invalide')


def merge_record(conn, table, key, record, excluded=()):
    raw = canonical(record)
    ident = record[key]
    # The target schema must represent exactly the exported fields.
    compatible = conn.execute(f"""
        SELECT (to_jsonb(x) - %s::text[]) = %s::jsonb
        FROM jsonb_populate_record(NULL::{table}, %s::jsonb) x
    """, (list(excluded), raw, raw)).fetchone()[0]
    if not compatible:
        raise ValueError(f'Schéma incompatible: {table}/{ident}')
    existing = conn.execute(f"""
        SELECT (to_jsonb(t) - %s::text[]) = %s::jsonb
        FROM {table} t WHERE {key}=%s
    """, (list(excluded), raw, ident)).fetchone()
    if existing is not None:
        if not existing[0]:
            raise ValueError(f'Conflit de contenu: {table}/{ident}')
        return False

    if table == 'legal_obligation':
        raw = canonical(dict(record, updated_at=record['created_at'], review_status='NEEDS_REVIEW'))
    conn.execute(f'INSERT INTO {table} SELECT * FROM jsonb_populate_record(NULL::{table}, %s::jsonb)', (raw,))
    return True


def import_snapshot(conn, origin, cohort, snapshot, execute):
    validate_snapshot(snapshot, cohort)
    inserted = existing = 0
    sources = {}
    seen_runs = {}
    with conn.transaction(force_rollback=not execute):
        conn.execute("SET LOCAL TIME ZONE 'UTC'")
        for table in ('legal_obligation_run', 'legal_obligation'):
            conn.execute(f'LOCK TABLE {table} IN SHARE ROW EXCLUSIVE MODE')
        for item in snapshot['items']:
            payload = json.loads(item['record'])
            run, record = payload['run'], payload['obligation']
            if (record['obligation_id'] != item['obligation_id'] or run['run_id'] != record['run_id']
                    or item['source_checksum'] != record['source_checksum']):
                raise ValueError('Provenance incohérente')
            jurisdiction = record['jurisdiction']
            if jurisdiction not in CORPORA:
                raise ValueError(f'Juridiction inconnue: {jurisdiction}')
            ident = record['eu_provision_id'] if jurisdiction == 'EU' else record['legi_version_id']
            key = (jurisdiction, ident)
            if key not in sources:
                table, column, content = CORPORA[jurisdiction]
                row = conn.execute(f'SELECT {content} FROM {table} WHERE {column}=%s FOR SHARE',
                                   (ident,)).fetchone()
                if not row or row[0] is None:
                    raise ValueError(f'Source absente: {jurisdiction}/{ident}')
                sources[key] = checksum(row[0])
            if sources[key] != record['source_checksum']:
                raise ValueError(f'Révision différente: {jurisdiction}/{ident}')
            run_id = run['run_id']
            if run_id not in seen_runs:
                merge_record(conn, 'legal_obligation_run', 'run_id', run)
                seen_runs[run_id] = run
            elif seen_runs[run_id] != run:
                raise ValueError(f'Run incohérent: {run_id}')
            if merge_record(conn, 'legal_obligation', 'obligation_id', record,
                            ('raw_output', 'updated_at', 'review_status')):
                inserted += 1
            else:
                existing += 1
        conn.execute("""
            INSERT INTO legal_cohort_import (origin,cohort_id,fingerprint,obligation_count)
            VALUES (%s,%s,%s,%s)
            ON CONFLICT DO NOTHING
        """, (origin, cohort, snapshot['fingerprint'], snapshot['count']))
    return dict(inserted=inserted, existing=existing, fingerprint=snapshot['fingerprint'])


def destination_records(conn, ids):
    """Return canonical payloads for existing destination UUIDs."""
    if not ids:
        return {}
    data = rows(conn, """
        SELECT o.obligation_id::text, jsonb_build_object(
            'obligation', to_jsonb(o) - ARRAY['raw_output','updated_at','review_status'],
            'run', to_jsonb(r)
        )::text AS record
        FROM legal_obligation o JOIN legal_obligation_run r USING (run_id)
        WHERE o.obligation_id = ANY(%s::uuid[])
    """, (ids,))
    return {item['obligation_id']: item['record'] for item in data}


def compare_manifest(conn, manifest):
    items = manifest['items']
    ids = [item['obligation_id'] for item in items]
    if (manifest['format'] != FORMAT or manifest['count'] != len(ids)
            or ids != sorted(set(ids))
            or checksum(''.join(i['fingerprint'] for i in items)) != manifest['fingerprint']):
        raise ValueError('Manifeste incohérent')
    local = destination_records(conn, ids)
    for item in items:
        ident = item['obligation_id']
        if ident in local and checksum(local[ident]) != item['fingerprint']:
            raise ValueError(f'Conflit de contenu: {ident}')
    return local, [ident for ident in ids if ident not in local]


def receive_missing(conn, origin, manifest, supplied):
    local, missing = compare_manifest(conn, manifest)
    allowed = {item['obligation_id'] for item in manifest['items']}
    if set(missing) - supplied.keys() or supplied.keys() - allowed:
        raise ValueError('Le lot ne couvre pas les UUID demandés')
    # A retry may supply an item already committed. Validate it against the same manifest.
    snapshot = dict(manifest, items=[
        dict(item, record=supplied.get(item['obligation_id'], local.get(item['obligation_id'])))
        for item in manifest['items']
    ])
    return import_snapshot(conn, origin, manifest['cohort_id'], snapshot, execute=True)
