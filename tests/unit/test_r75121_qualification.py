import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Isolated import of the patch without importing the full application.
legal = types.ModuleType('legal'); legal.__path__ = [str(ROOT / 'legal')]
obligations = types.ModuleType('legal.obligations'); obligations.__path__ = [str(ROOT / 'legal' / 'obligations')]
sys.modules.setdefault('legal', legal)
sys.modules.setdefault('legal.obligations', obligations)
from legal.obligations.match_qualification import qualify, qualification_id


def c(**kwargs):
    value = dict(actor='préfet', modality='OBLIGATION',
                 action='indiquer les droits et obligations',
                 object='droits et obligations définis par arrêté')
    value.update(kwargs)
    return value


def q(a, b, da=1, db=1):
    return qualify(a, b, {'score': 0.65}, da, db)


def test_prefet_recipient_confusion_is_not_equivalence():
    a = c(actor='', action="recevoir l'indication des droits et obligations",
          object='ouverture de la procédure de classement')
    b = c()
    result = q(a, b)
    assert result['category'] != 'POSSIBLE_EQUIVALENCE'
    assert result['review_priority'] == 'HIGH'
    assert 'MISSING_ACTOR' in result['flags']


def test_technical_standards_low_object_similarity():
    a = c(actor='organismes chargés des analyses', action='respecter les normes techniques',
          object='articles R. 4412-51-2 et normes techniques')
    b = c(actor='', action='respecter les normes techniques', object='accréditation des organismes')
    result = q(a, b, 2, 1)
    assert result['category'] == 'INSUFFICIENT_EVIDENCE'
    assert 'LOW_OBJECT_SIMILARITY' in result['flags']
    assert 'MULTIPLE_POSSIBLE_MATCHES' in result['flags']


def test_different_explicit_actors_flagged_not_proven():
    result = q(c(actor='préfet'), c(actor='établissement'))
    assert result['category'] == 'SAME_PASSAGE_DIFFERENT_ROLE'
    assert result['review_priority'] == 'HIGH'


def test_identical_fields_possible_equivalence_only():
    result = q(c(), c())
    assert result['category'] == 'POSSIBLE_EQUIVALENCE'
    assert result['legal_status'] == 'NOT_VALIDATED'


def test_multiple_links_priority():
    result = q(c(), c(), 2, 1)
    assert result['review_priority'] == 'HIGH'
    assert 'MULTIPLE_POSSIBLE_MATCHES' in result['flags']


def test_distinct_duty_category():
    result = q(c(action='informer les salariés', object='leurs droits'),
               c(action='contrôler les installations', object='normes techniques'))
    assert result['category'] == 'SAME_PASSAGE_DIFFERENT_DUTY'


def test_qualification_id_deterministic():
    assert qualification_id('abc') == qualification_id('abc')
    assert qualification_id('abc') != qualification_id('def')
