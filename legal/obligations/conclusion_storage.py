"""Read current groups and append immutable dossier revisions."""
from .conclusions import build_dossier
from .extract import checksum
from .reconciliation import canonical, rows
from .specialized import digest

GROUPS = """
    SELECT g.group_id::text, g.jurisdiction, g.source_id, g.source_checksum,
           g.obligation_id::text, g.dimension, g.result,
           CASE WHEN g.jurisdiction = 'EU' THEN e.text ELSE v.contenu END AS source_text
    FROM legal_assertion_group_current g
    JOIN legal_assertion_current_group c USING (group_id)
    LEFT JOIN eu_provision e ON g.jurisdiction = 'EU' AND g.source_id = e.provision_id
    LEFT JOIN version v ON g.jurisdiction = 'FR' AND g.source_id = v.id::text
    WHERE g.group_id = ANY(%s::uuid[])
      AND (c.jurisdiction, c.source_id) = (g.jurisdiction, g.source_id)
"""


def load_groups(conn, group_ids, *, include_assertions=False):
    groups = rows(conn, GROUPS, (group_ids,))
    fresh = {
        g['group_id']: g for g in groups
        if isinstance(g['source_text'], str) and checksum(g['source_text']) == g['source_checksum']
    }
    if include_assertions:
        assertions = rows(conn, """
            SELECT m.group_id::text, a.assertion_id::text, a.value, a.evidence,
                   a.provenance, a.assertion_kind, a.assertion_version
            FROM legal_assertion_group_member m
            JOIN legal_obligation_assertion a USING (assertion_id)
            JOIN legal_assertion_group g USING (group_id)
            WHERE m.group_id = ANY(%s::uuid[])
              AND (g.jurisdiction, g.source_id, g.source_checksum, g.dimension)
                  = (a.jurisdiction, a.source_id, a.source_checksum, a.dimension)
              AND g.obligation_id IS NOT DISTINCT FROM a.obligation_id
            ORDER BY m.group_id, a.assertion_id
        """, (list(fresh),))
        for g in fresh.values():
            g['assertions'] = []
        for assertion in assertions:
            fresh[assertion.pop('group_id')]['assertions'].append(assertion)
        for g in fresh.values():
            if ({a['assertion_id'] for a in g['assertions']} != set(g['result']['members'])
                    or not g['assertions']):
                raise ValueError(f"Groupe incohérent: {g['group_id']}")
    return fresh


def publish(conn, spec, *, execute=False):
    from uuid import UUID
    group_ids = spec['group_ids']
    if not isinstance(group_ids, list) or not group_ids:
        raise ValueError('group_ids: liste non vide requise')
    group_ids = sorted({str(UUID(value)) for value in group_ids})
    groups = load_groups(conn, group_ids, include_assertions=True)
    missing = sorted(set(group_ids) - groups.keys())
    if missing:
        raise ValueError('Groupes absents, remplacés ou périmés: ' + ', '.join(missing))
    result = build_dossier(spec, groups.values())
    fingerprint = digest(result)
    inserted = 0
    if execute:
        inserted = conn.execute("""
            INSERT INTO legal_conclusion (fingerprint, dossier_id, conclusion_version, result)
            VALUES (%s, %s, %s, %s::jsonb)
            ON CONFLICT (fingerprint) DO NOTHING
        """, (fingerprint, result['dossier_id'], result['version'], canonical(result))).rowcount
    return dict(fingerprint=fingerprint, inserted=inserted,
                mode='execute' if execute else 'dry-run', result=result)


def inspect(conn, dossier_id, fingerprint=None, limit=20):
    if fingerprint:
        versions = rows(conn, """
            SELECT fingerprint, created_at, result FROM legal_conclusion
            WHERE dossier_id = %s AND fingerprint = %s
        """, (dossier_id, fingerprint))
    else:
        versions = rows(conn, """
            SELECT fingerprint, created_at, result FROM legal_conclusion
            WHERE dossier_id = %s ORDER BY created_at DESC, fingerprint LIMIT %s
        """, (dossier_id, limit))
    group_ids = {g['group_id'] for v in versions for g in v['result']['groups']}
    fresh = load_groups(conn, sorted(group_ids)) if group_ids else {}
    for version in versions:
        stale = sorted(g['group_id'] for g in version['result']['groups'] if g['group_id'] not in fresh)
        version.update(freshness='STALE' if stale else 'CURRENT_AT_READ', stale_groups=stale)
    return versions
