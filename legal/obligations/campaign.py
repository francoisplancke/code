"""R7.5.1 corpus campaign helpers; no legal completeness assertion."""
from __future__ import annotations
from dataclasses import dataclass
from .extract import checksum
from .cascade import POLICY_VERSION

MAX_SOURCE_CHARS = 12000  # Existing cascade/storage contract; no silent truncation.

@dataclass(frozen=True)
class Source:
    jurisdiction: str
    source_id: str
    text: str

    @property
    def digest(self):
        return checksum(self.text)


def classify_result(result: dict, length: int) -> tuple[str, int]:
    """Technical coverage only. SKIPPED is reconciled from persisted cascade status."""
    status = result['status']
    if status in ('COMPLETED', 'NEEDS_REVIEW'):
        return 'PROCESSED_FULL', length
    if status in ('FAILED', 'CREDIT_EXHAUSTED'):
        return 'FAILED', 0
    raise ValueError(f'unrecognized or unverified cascade result: {status}')


def record(conn, source: Source, processing: str, processed_chars: int,
           cascade_status: str | None = None, details: dict | None = None):
    import json
    if processed_chars > len(source.text) or processed_chars < 0:
        raise ValueError('invalid processed character count')
    conn.execute('''INSERT INTO legal_source_completeness
        (jurisdiction,source_id,source_checksum,extraction_policy_version,
         processing_status,source_length,processed_chars,cascade_status,assessment_details)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb)
        ON CONFLICT (jurisdiction,source_id,source_checksum,extraction_policy_version)
        DO UPDATE SET processing_status=EXCLUDED.processing_status,
          source_length=EXCLUDED.source_length,processed_chars=EXCLUDED.processed_chars,
          cascade_status=EXCLUDED.cascade_status,
          assessment_details=legal_source_completeness.assessment_details || EXCLUDED.assessment_details,
          updated_at=now()
        -- A human legal completeness assessment is never overwritten by a campaign.
        ''', (source.jurisdiction,source.source_id,source.digest,POLICY_VERSION,
              processing,len(source.text),processed_chars,cascade_status,json.dumps(details or {})))


def select_sources(conn, jurisdiction: str, *, limit: int, min_chars: int = 1, retry_failed: bool = False):
    """Deterministic keyset selection of sources not yet covered in current policy.

    The checksum check makes changed source text eligible for a new processing record.
    """
    table, ident, content = (('eu_provision','provision_id','text') if jurisdiction == 'EU'
                             else ('version','id','contenu'))
    rows = conn.execute(f'''SELECT s.{ident}::text, s.{content}
       FROM {table} s
       WHERE s.{content} IS NOT NULL AND length(s.{content}) >= %s
         AND NOT EXISTS (
           SELECT 1 FROM legal_source_completeness c
           WHERE c.jurisdiction=%s AND c.source_id=s.{ident}::text
             AND c.source_checksum=encode(sha256(convert_to(s.{content},'UTF8')),'hex')
             AND c.extraction_policy_version=%s
             AND (c.processing_status IN ('PROCESSED_FULL','PROCESSED_PARTIAL')
                  OR (c.processing_status='FAILED' AND NOT %s)))
         AND NOT EXISTS (
           SELECT 1 FROM legal_extraction_cascade x
           WHERE x.jurisdiction=%s AND x.source_id=s.{ident}::text
             AND x.source_checksum=encode(sha256(convert_to(s.{content},'UTF8')),'hex')
             AND x.policy_version=%s AND x.status='RUNNING')
       ORDER BY s.{ident} LIMIT %s''',
       (min_chars,jurisdiction,POLICY_VERSION,retry_failed,jurisdiction,POLICY_VERSION,limit)).fetchall()
    return [Source(jurisdiction,str(id_),text) for id_,text in rows]


def existing_status(conn, source: Source):
    row = conn.execute('''SELECT status FROM legal_extraction_cascade
        WHERE jurisdiction=%s AND source_id=%s AND source_checksum=%s AND policy_version=%s''',
        (source.jurisdiction,source.source_id,source.digest,POLICY_VERSION)).fetchone()
    return row[0] if row else None
