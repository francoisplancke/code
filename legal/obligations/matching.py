"""R7.5.1.2: deterministic, non-destructive candidate-pair suggestions.

Suggestions are NOT legal equivalence, do not change review/completeness, and
never write to legal_obligation or candidate groups.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import re
import unicodedata

MATCH_VERSION = 'r7.5.1.2-evidence-v1'


def norm(value):
    return ' '.join(unicodedata.normalize('NFKC', str(value or '')).casefold().split())


def tokens(value):
    return set(re.findall(r'\w+', norm(value), flags=re.UNICODE))


def jaccard(a, b):
    a, b = tokens(a), tokens(b)
    return len(a & b) / len(a | b) if a and b else 0.0


def overlap(a, b):
    """Fraction of shorter interval covered; offsets are end-exclusive."""
    x1, x2, y1, y2 = (a.get('span_start'), a.get('span_end'), b.get('span_start'), b.get('span_end'))
    if None in (x1, x2, y1, y2) or x2 <= x1 or y2 <= y1:
        return None
    return max(0, min(x2, y2) - max(x1, y1)) / min(x2 - x1, y2 - y1)


def assess_pair(a, b):
    """Return a possible match only with shared, auditable textual evidence.

    A matching modality is mandatory. Conflicting explicit actors are excluded
    unless normalized identical. This deliberately sacrifices recall to avoid
    false legal equivalence; other pairs remain untouched and unclassified.
    """
    if str(a['obligation_id']) == str(b['obligation_id']):
        return None
    if norm(a.get('modality')) != norm(b.get('modality')):
        return None
    actor_a, actor_b = norm(a.get('actor')), norm(b.get('actor'))
    if actor_a and actor_b and actor_a != actor_b:
        return None
    ov = overlap(a, b)
    excerpt_sim = jaccard(a.get('source_excerpt'), b.get('source_excerpt'))
    action_sim = jaccard(a.get('action'), b.get('action'))
    object_sim = jaccard(a.get('object'), b.get('object'))
    same_excerpt = bool(norm(a.get('source_excerpt'))) and norm(a.get('source_excerpt')) == norm(b.get('source_excerpt'))
    # Require source evidence AND semantic field overlap; no text-only promotion.
    evidence = same_excerpt or (ov is not None and ov >= 0.5) or excerpt_sim >= 0.75
    semantics = action_sim >= 0.35 or (action_sim >= 0.2 and object_sim >= 0.4)
    if not evidence or not semantics:
        return None
    score = round(0.4 * (1 if same_excerpt else max(ov or 0, excerpt_sim)) + 0.4 * action_sim + 0.2 * object_sim, 4)
    reasons = []
    if same_excerpt: reasons.append('SAME_EXCERPT')
    if ov is not None and ov >= 0.5: reasons.append('OVERLAPPING_OFFSETS')
    if excerpt_sim >= 0.75: reasons.append('SIMILAR_EXCERPT')
    reasons.append('COMPATIBLE_MODALITY_ACTOR')
    reasons.append('ACTION_OVERLAP')
    return {'relation': 'POSSIBLE_MATCH', 'score': score, 'reasons': reasons,
            'evidence': {'offset_overlap': ov, 'excerpt_jaccard': round(excerpt_sim, 4),
                         'action_jaccard': round(action_sim, 4), 'object_jaccard': round(object_sim, 4)}}


def pair_id(jurisdiction, source_id, checksum, a, b):
    ids = sorted((str(a), str(b)))
    value = json.dumps([MATCH_VERSION, jurisdiction, source_id, checksum, *ids], separators=(',', ':'))
    return hashlib.sha256(value.encode()).hexdigest()


SELECT = '''
SELECT o.obligation_id, o.jurisdiction,
 COALESCE(o.eu_provision_id,o.legi_version_id::text) AS source_id,
 o.source_checksum,o.modality,o.actor,o.action,o.object,
 o.source_excerpt,o.span_start,o.span_end,
 COALESCE(r.provider,'unknown') AS provider
FROM legal_obligation o
JOIN legal_obligation_run r ON r.run_id=o.run_id
JOIN legal_obligation_candidate_member m ON m.obligation_id=o.obligation_id
WHERE o.jurisdiction=%s
  AND COALESCE(o.eu_provision_id,o.legi_version_id::text)=%s
  AND o.source_checksum=%s AND r.status='SUCCEEDED'
ORDER BY o.obligation_id
'''


def match_source(conn, jurisdiction, source_id, checksum, *, max_candidates=250):
    """Atomically replace suggestions for one source revision/version.

    Large sources are refused before deleting existing suggestions; avoids
    unbounded O(n^2) pairing. Use a targeted offline analysis for such sources.
    """
    from psycopg.rows import dict_row
    with conn.transaction():
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(SELECT, (jurisdiction, source_id, checksum))
            rows = cur.fetchall()
        if len(rows) > max_candidates:
            raise ValueError(f'{len(rows)} candidates exceeds --max-candidates={max_candidates}')
        suggestions = []
        for a, b in itertools.combinations(rows, 2):
            # Match across different models only. Same-provider exact duplicates
            # are already visible in R7.5.1.1 and must not be silently merged.
            if norm(a['provider']) == norm(b['provider']):
                continue
            result = assess_pair(a, b)
            if result:
                lo, hi = sorted((str(a['obligation_id']), str(b['obligation_id'])))
                suggestions.append((pair_id(jurisdiction, source_id, checksum, lo, hi), lo, hi, result))
        conn.execute('''DELETE FROM legal_obligation_candidate_match
            WHERE jurisdiction=%s AND source_id=%s AND source_checksum=%s AND match_version=%s''',
            (jurisdiction, source_id, checksum, MATCH_VERSION))
        for pid, lo, hi, result in suggestions:
            conn.execute('''INSERT INTO legal_obligation_candidate_match
                (match_id,jurisdiction,source_id,source_checksum,match_version,
                 obligation_id_a,obligation_id_b,relation,score,reasons,evidence)
                VALUES (%s,%s,%s,%s,%s,%s::uuid,%s::uuid,%s,%s,%s::jsonb,%s::jsonb)''',
                (pid, jurisdiction, source_id, checksum, MATCH_VERSION, lo, hi,
                 result['relation'], result['score'], json.dumps(result['reasons']),
                 json.dumps(result['evidence'])))
    return {'source_id': source_id, 'candidates': len(rows), 'possible_matches': len(suggestions)}
