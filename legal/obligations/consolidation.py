"""R7.5.1.1: lossless, exact-field grouping of already stored candidates.

Never drops a legal_obligation row or infers legal equivalence. Source checksum
separates revisions. Grouping is deterministic, and no LLM is called.
"""
from __future__ import annotations
import hashlib
import json
import unicodedata
from collections import defaultdict

GROUPING_VERSION = 'r7.5.1.1-exact-v1'
FIELDS = ('modality','actor','action','object','conditions','exceptions',
          'deadline','frequency','threshold','territorial_scope','temporal_scope',
          'source_excerpt','span_start','span_end')


def canonical(value):
    if isinstance(value, str):
        return ' '.join(unicodedata.normalize('NFKC', value).split()).casefold()
    if isinstance(value, list):
        return [canonical(v) for v in value]
    if isinstance(value, dict):
        return {k: canonical(v) for k,v in sorted(value.items())}
    return value


def group_key(row):
    data = [GROUPING_VERSION, row['jurisdiction'], str(row['source_id']),
            row['source_checksum']] + [canonical(row[k]) for k in FIELDS]
    payload = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',',':'), default=str)
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def groups_for_rows(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[group_key(row)].append(row)
    return groups


SELECT = '''
SELECT o.obligation_id,o.jurisdiction,
 COALESCE(o.eu_provision_id,o.legi_version_id::text) AS source_id,
 o.source_checksum,o.modality,o.actor,o.action,o.object,o.conditions,
 o.exceptions,o.deadline,o.frequency,o.threshold,o.territorial_scope,
 o.temporal_scope,o.source_excerpt,o.span_start,o.span_end,
 COALESCE(r.provider,'unknown') AS provider
FROM legal_obligation o JOIN legal_obligation_run r ON r.run_id=o.run_id
WHERE o.jurisdiction=%s AND COALESCE(o.eu_provision_id,o.legi_version_id::text)=%s
  AND o.source_checksum=%s AND r.status='SUCCEEDED'
ORDER BY o.obligation_id
'''


def consolidate_source(conn, jurisdiction, source_id, digest):
    """Atomic per-source rebuild; groups and membership only, never canonical obligations."""
    from psycopg.rows import dict_row
    with conn.transaction():
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(SELECT,(jurisdiction,source_id,digest))
            rows = cur.fetchall()
        groups = groups_for_rows(rows)
        # Remove only the derived groups for this exact source revision.
        conn.execute('''DELETE FROM legal_obligation_candidate_group
            WHERE jurisdiction=%s AND source_id=%s AND source_checksum=%s
              AND grouping_version=%s''',(jurisdiction,source_id,digest,GROUPING_VERSION))
        for group_id,members in groups.items():
            providers=sorted(set(str(m['provider']) for m in members))
            conn.execute('''INSERT INTO legal_obligation_candidate_group
              (group_id,jurisdiction,source_id,source_checksum,grouping_version,
               member_count,provider_count,providers)
              VALUES (%s,%s,%s,%s,%s,%s,%s,%s::jsonb)''',
              (group_id,jurisdiction,source_id,digest,GROUPING_VERSION,
               len(members),len(providers),json.dumps(providers)))
            for m in members:
                conn.execute('''INSERT INTO legal_obligation_candidate_member
                    (obligation_id,group_id,provider) VALUES (%s,%s,%s)''',
                    (m['obligation_id'],group_id,m['provider']))
    return {'source_id':source_id,'candidates':len(rows),'groups':len(groups)}
