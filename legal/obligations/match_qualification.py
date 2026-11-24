"""R7.5.1.2.1: explainable triage of existing candidate match proposals.

No legal equivalence is inferred. Categories are review hypotheses only.
"""
from __future__ import annotations

import hashlib
import json

from .matching import jaccard, norm

QUALIFICATION_VERSION = 'r7.5.1.2.1-triage-v1'


def qualify(a, b, match, degree_a=1, degree_b=1):
    """Classify a pair conservatively; no candidate or original match mutations."""
    action_similarity = jaccard(a.get('action'), b.get('action'))
    object_similarity = jaccard(a.get('object'), b.get('object'))
    actor_a, actor_b = norm(a.get('actor')), norm(b.get('actor'))
    flags = []
    if not actor_a or not actor_b:
        flags.append('MISSING_ACTOR')
    elif actor_a != actor_b:
        flags.append('DIFFERENT_EXPLICIT_ACTORS')
    if object_similarity < 0.15:
        flags.append('LOW_OBJECT_SIMILARITY')
    if action_similarity < 0.45:
        flags.append('LOW_ACTION_SIMILARITY')
    if degree_a > 1 or degree_b > 1:
        flags.append('MULTIPLE_POSSIBLE_MATCHES')
    # Shared citations can encode duties, rights and recipients. Without
    # explicit semantic role extraction, NEVER assert role reversal as fact.
    if 'DIFFERENT_EXPLICIT_ACTORS' in flags:
        category = 'SAME_PASSAGE_DIFFERENT_ROLE'
    elif 'LOW_OBJECT_SIMILARITY' in flags and 'LOW_ACTION_SIMILARITY' in flags:
        category = 'SAME_PASSAGE_DIFFERENT_DUTY'
    elif 'MISSING_ACTOR' in flags or 'LOW_OBJECT_SIMILARITY' in flags:
        category = 'INSUFFICIENT_EVIDENCE'
    elif action_similarity >= 0.65 and object_similarity >= 0.5:
        category = 'POSSIBLE_EQUIVALENCE'
    else:
        category = 'INSUFFICIENT_EVIDENCE'
    priority = 'HIGH' if ('MISSING_ACTOR' in flags or
                          'DIFFERENT_EXPLICIT_ACTORS' in flags or
                          'LOW_OBJECT_SIMILARITY' in flags or
                          'MULTIPLE_POSSIBLE_MATCHES' in flags) else 'NORMAL'
    return {'category': category, 'review_priority': priority, 'flags': flags,
            'evidence': {'action_jaccard': round(action_similarity, 4),
                         'object_jaccard': round(object_similarity, 4),
                         'degree_a': degree_a, 'degree_b': degree_b,
                         'actor_a_present': bool(actor_a), 'actor_b_present': bool(actor_b),
                         'original_score': float(match['score'])},
            'legal_status': 'NOT_VALIDATED'}


def qualification_id(match_id):
    return hashlib.sha256(f'{QUALIFICATION_VERSION}:{match_id}'.encode()).hexdigest()


SELECT = '''
SELECT m.match_id,m.jurisdiction,m.source_id,m.source_checksum,m.match_version,
       m.obligation_id_a,m.obligation_id_b,m.score,m.reasons,m.evidence,
       a.actor AS actor_a,a.modality AS modality_a,a.action AS action_a,
       a.object AS object_a,a.source_excerpt AS source_excerpt_a,
       a.span_start AS span_start_a,a.span_end AS span_end_a,
       b.actor AS actor_b,b.modality AS modality_b,b.action AS action_b,
       b.object AS object_b,b.source_excerpt AS source_excerpt_b,
       b.span_start AS span_start_b,b.span_end AS span_end_b
FROM legal_obligation_candidate_match m
JOIN legal_obligation a ON a.obligation_id=m.obligation_id_a
JOIN legal_obligation b ON b.obligation_id=m.obligation_id_b
WHERE (%s::text IS NULL OR m.jurisdiction=%s)
  AND (%s::text IS NULL OR m.source_id=%s)
ORDER BY m.jurisdiction,m.source_id,m.match_id
LIMIT %s
'''


def triage(conn, jurisdiction=None, source_id=None, limit=500, dry_run=False):
    """Return review report rows; optionally upsert versioned qualifications.

    Degree counts are based on *all* matches in the source/version, not only
    the selected limit. A read-only run never writes anything.
    """
    from psycopg.rows import dict_row
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(SELECT, (jurisdiction, jurisdiction, source_id, source_id, limit))
        matches = cur.fetchall()
    report = []
    for m in matches:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''SELECT obligation_id_a,obligation_id_b FROM legal_obligation_candidate_match
                WHERE jurisdiction=%s AND source_id=%s AND source_checksum=%s AND match_version=%s''',
                (m['jurisdiction'], m['source_id'], m['source_checksum'], m['match_version']))
            pairs = cur.fetchall()
        degrees = {}
        for pair in pairs:
            for key in ('obligation_id_a', 'obligation_id_b'):
                ident = str(pair[key])
                degrees[ident] = degrees.get(ident, 0) + 1
        a = {k[:-2]: v for k, v in m.items() if k.endswith('_a') and k not in ('obligation_id_a',)}
        b = {k[:-2]: v for k, v in m.items() if k.endswith('_b') and k not in ('obligation_id_b',)}
        result = qualify(a, b, m, degrees.get(str(m['obligation_id_a']), 1),
                         degrees.get(str(m['obligation_id_b']), 1))
        item = {'jurisdiction': m['jurisdiction'], 'source_id': m['source_id'],
                'source_checksum': m['source_checksum'], 'match_id': m['match_id'],
                'match_version': m['match_version'], 'score': float(m['score']),
                'obligation_id_a': str(m['obligation_id_a']),
                'obligation_id_b': str(m['obligation_id_b']),
                'candidate_a': a, 'candidate_b': b, **result}
        report.append(item)
    if not dry_run:
        with conn.transaction():
            for item in report:
                conn.execute('''INSERT INTO legal_obligation_candidate_match_qualification
                    (qualification_id,match_id,qualification_version,category,review_priority,flags,evidence)
                    VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb)
                    ON CONFLICT (match_id,qualification_version) DO UPDATE SET
                    category=EXCLUDED.category,review_priority=EXCLUDED.review_priority,
                    flags=EXCLUDED.flags,evidence=EXCLUDED.evidence,updated_at=now()''',
                    (qualification_id(item['match_id']), item['match_id'], QUALIFICATION_VERSION,
                     item['category'], item['review_priority'], json.dumps(item['flags']),
                     json.dumps(item['evidence'])))
    return report
