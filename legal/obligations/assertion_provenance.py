import uuid
from .assertion_schema import VERSION, DIMENSIONS
from .specialized import digest
from .extract import checksum


def verify(text, expected, evidence):
    if not isinstance(text, str) or checksum(text) != expected:
        return 'STALE_SOURCE'
    if not evidence or not all(isinstance(e, dict) and type(e.get('start')) is int
        and type(e.get('end')) is int and 0 <= e['start'] < e['end'] <= len(text)
        and text[e['start']:e['end']] == e.get('text') for e in evidence):
        return 'UNVERIFIED'
    return 'EXACT'


def assertion(scope, obligation_id, dimension, value, kind, evidence, provenance, text):
    if dimension not in DIMENSIONS:
        raise ValueError('unknown dimension')
    row = dict(jurisdiction=scope['jurisdiction'], source_id=str(scope['source_id']),
               source_checksum=scope['source_checksum'], obligation_id=str(obligation_id) if obligation_id else None,
               dimension=dimension, value=value, assertion_kind=kind, evidence=evidence,
               evidence_status=verify(text, scope['source_checksum'], evidence), provenance=provenance,
               assertion_version=VERSION, semantic_review_required=True)
    row['fingerprint'] = digest(row)
    row['assertion_id'] = str(uuid.uuid5(uuid.NAMESPACE_URL, 'legal-assertion:'+row['fingerprint']))
    return row
