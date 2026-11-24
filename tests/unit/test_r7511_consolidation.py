from legal.obligations.consolidation import group_key,groups_for_rows


def row(**kw):
    d=dict(jurisdiction='FR',source_id='s',source_checksum='abc',modality='OBLIGATION',
           actor='Employeur',action='Informer',object='salariés',conditions=[],exceptions=[],
           deadline=None,frequency=None,threshold=None,territorial_scope=None,
           temporal_scope=None,source_excerpt='Les employeurs informent les salariés.',
           span_start=0,span_end=38,provider='local',obligation_id='1')
    d.update(kw)
    return d


def test_exact_normalization_groups_typography():
    assert group_key(row()) == group_key(row(actor=' EMPLOYEUR ',action='informer'))


def test_distinct_legal_fields_not_merged():
    assert group_key(row()) != group_key(row(conditions=['avant embauche']))
    assert group_key(row()) != group_key(row(span_start=5))
    assert group_key(row()) != group_key(row(source_checksum='def'))


def test_union_preserves_every_candidate():
    rows=[row(),row(provider='gemini',obligation_id='2'),row(action='déclarer',obligation_id='3')]
    groups=groups_for_rows(rows)
    assert len(groups)==2
    assert sum(map(len,groups.values()))==3
