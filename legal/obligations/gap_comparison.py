from .evidence_alignment import norm, aligned


def compare(gap, data):
    action = norm(gap.get('action'))
    matches = [c for c in data['candidates'] if action and norm(c.get('action')) == action]
    ids = {e.get('id') for e in gap.get('evidence', []) if e.get('id')}
    return {'candidate_ids': [str(c['obligation_id']) for c in matches],
            'alignment_mismatch': bool(matches and ids and all(aligned(c,data['text']) and not ids.intersection(aligned(c,data['text'])) for c in matches))}
