from copy import deepcopy

import pytest

from legal.obligations import conclusion_storage as storage
from legal.obligations.conclusions import build_dossier, summarize
from legal.obligations.extract import checksum


def group(group_id, jurisdiction, value='publication', dimension='ACTION'):
    text = 'publication'
    return dict(group_id=group_id, jurisdiction=jurisdiction, source_id=jurisdiction,
                source_checksum=checksum(text), source_text=text, obligation_id='candidate',
                dimension=dimension, result={'diagnostics': [], 'relations': []},
                assertions=[dict(value=value, evidence=[dict(start=0, end=len(text), text=text)])])


@pytest.fixture
def dossier():
    return dict(
        dossier_id='pilote', as_of='2026-12-04', scope_reference='Rattachement documenté',
        comparison=dict(classification='FR_ADDITION', rationale='Hypothèse à vérifier',
                        eu_groups=['eu'], fr_groups=['fr']),
        benefits_and_risks='Évaluer la visibilité du dispositif',
        cost_basis='EUR 2026, scénario illustratif',
        current=[dict(id='publication', label='Publier', actor='Administration', trigger='Ouverture',
                      evidence_groups=['fr'], assumptions='hypothèses illustratives',
                      cost=dict(population=[10, 20], frequency=[2, 2], active_minutes=[30, 30],
                                hourly_rate=[60, 60], fee_per_occurrence=[0, 0]))],
        simplified=[],
    )


def test_dossier_cost_and_activity_changes(dossier):
    result = build_dossier(dossier, [group('eu', 'EU'), group('fr', 'FR')])
    assert result['annual_cost']['savings'] == ['600.00', '1200.00']
    assert result['activity_changes']['removed'] == ['publication']
    assert result['review_status'] == 'REVIEW_REQUIRED'
    assert result['groups'][0]['provisional_value'] == 'publication'


def test_uncertain_actor_variants_are_preserved():
    candidate = group('fr', 'FR', 'administration', 'ACTOR')
    candidate['assertions'].append(dict(candidate['assertions'][0], value='entreprise'))
    result = summarize(candidate)
    assert result['provisional_value'] is None
    assert len(result['alternatives']) == 2
    assert 'COMPETING_VALUES' in result['uncertainties']


def test_rejects_bad_evidence_and_dependency(dossier):
    fr = group('fr', 'FR')
    fr['assertions'][0]['evidence'][0]['text'] = 'mauvaise citation'
    with pytest.raises(ValueError, match='comparison.fr_groups'):
        build_dossier(dossier, [group('eu', 'EU'), fr])
    invalid = deepcopy(dossier)
    invalid['current'][0]['after'] = ['publication']
    with pytest.raises(ValueError, match='cycle'):
        build_dossier(invalid, [group('eu', 'EU'), group('fr', 'FR')])


def test_current_group_freshness_uses_corpus_checksum(monkeypatch):
    active = group('eu', 'EU')
    stale = dict(group('fr', 'FR'), source_text='nouvelle version')
    monkeypatch.setattr(storage, 'rows', lambda *args: [active, stale])
    assert set(storage.load_groups(None, ['eu', 'fr'])) == {'eu'}


def test_dossier_is_repeatable_and_subtracts_opposite_bounds(dossier):
    simplified = deepcopy(dossier['current'][0])
    simplified['cost']['population'] = [5, 15]
    dossier['simplified'] = [simplified]
    groups = [group('eu', 'EU'), group('fr', 'FR')]
    result = build_dossier(dossier, groups)
    assert result == build_dossier(dossier, reversed(groups))
    assert result['annual_cost']['savings'] == ['-300.00', '900.00']
