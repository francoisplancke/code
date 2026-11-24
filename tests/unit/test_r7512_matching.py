import importlib.util
from pathlib import Path

path = Path(__file__).resolve().parents[2] / 'legal' / 'obligations' / 'matching.py'
spec = importlib.util.spec_from_file_location('r7512_matching', path)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def candidate(**changes):
    base = dict(obligation_id='00000000-0000-0000-0000-000000000001',
                modality='OBLIGATION', actor='employeur', action='assurer la sécurité des salariés',
                object='protection des salariés', source_excerpt='L’employeur doit assurer la sécurité des salariés.',
                span_start=10, span_end=65)
    base.update(changes)
    return base


def test_overlap_and_possible_match():
    a, b = candidate(), candidate(obligation_id='00000000-0000-0000-0000-000000000002',span_start=15,span_end=60)
    result = m.assess_pair(a,b)
    assert result['relation'] == 'POSSIBLE_MATCH'
    assert 'OVERLAPPING_OFFSETS' in result['reasons']


def test_different_modalities_not_matched():
    assert m.assess_pair(candidate(),candidate(modality='EXEMPTION')) is None


def test_explicit_actor_conflict_not_matched():
    assert m.assess_pair(candidate(),candidate(actor='salarié')) is None


def test_unrelated_text_not_matched():
    assert m.assess_pair(candidate(),candidate(action='publier un rapport annuel',object='registre',
         source_excerpt='Un registre doit être publié chaque année.',span_start=100,span_end=145)) is None


def test_missing_offsets_can_match_exact_excerpt():
    a = candidate(span_start=None,span_end=None)
    b = candidate(obligation_id='00000000-0000-0000-0000-000000000002',span_start=None,span_end=None)
    assert m.assess_pair(a,b)['relation'] == 'POSSIBLE_MATCH'


def test_no_evidence_no_match():
    assert m.assess_pair(candidate(source_excerpt='Texte A',span_start=None,span_end=None),
                         candidate(source_excerpt='Texte B',span_start=None,span_end=None)) is None


def test_pair_id_symmetric_and_versioned():
    a,b='a','b'
    assert m.pair_id('EU','s','checksum',a,b) == m.pair_id('EU','s','checksum',b,a)
    assert m.pair_id('EU','s','checksum',a,b) != m.pair_id('FR','s','checksum',a,b)


def test_normalization():
    assert m.norm('  SÉCURITÉ   des salariés ') == 'sécurité des salariés'
