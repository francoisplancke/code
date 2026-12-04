"""Conservative textual signals, not entailment."""
import re
import unicodedata
from itertools import combinations
from .constrained import segments


def norm(value):
    return ' '.join(re.findall(r'\w+', unicodedata.normalize('NFKC', str(value or '')).casefold()))


def aligned(candidate, text):
    q = candidate.get('source_excerpt') or ''
    if not q or text.count(q) != 1:
        return []
    start = text.index(q)
    return [s['id'] for s in segments(text) if s['start'] < start+len(q) and s['end'] > start]


def pairs(data):
    cs = data['candidates']; by_id = {str(c['obligation_id']): c for c in cs}
    found = {}
    for m in data.get('matches', []):
        a,b = sorted(str(m[k]) for k in ('obligation_id_a','obligation_id_b'))
        if a != b and a in by_id and b in by_id:
            found[(a,b)] = ['EXISTING_MATCH']
    for a,b in combinations(cs,2):
        if set(aligned(a,data['text'])) & set(aligned(b,data['text'])):
            key = tuple(sorted(str(c['obligation_id']) for c in (a,b)))
            found.setdefault(key, []).append('SHARED_SEGMENT')
    return [(by_id[a],by_id[b],reasons) for (a,b),reasons in sorted(found.items())]
