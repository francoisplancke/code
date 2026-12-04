from legal.obligations.actor_ontology import Ontology
from legal.obligations.catalog_query import _args
from scripts.propose_actor_normalization import validate
import pytest

def test_dynamic():
    o=Ontology([('preteurs','*','PRETEUR',None),('prefet de region','FR','PREFET','de région')])
    assert o.classify('Les prêteurs','EU').actor_code=='PRETEUR'
    assert o.classify('préfet de région','FR').qualifier=='de région'
    assert o.classify('préfet de région','EU').status=='UNRESOLVED'
    assert o.classify('Ils','EU').reason=='ANAPHORA'
    assert o.classify('La facture','EU').reason=='NON_ACTOR_SUBJECT'
    assert o.classify('employeur ou salarié','FR').reason=='COMPOSITE_ACTOR'
    assert o.version!=Ontology([]).version
    assert _args({'actor':'PRETEUR'})['actor']=='PRETEUR'

def test_conflict():
    o=Ontology([('acteur','*','A',None),('acteur','*','B',None)])
    assert o.classify('acteur','EU').reason=='AMBIGUOUS_ACTOR'

def test_evidence():
    raw='{"actors":[{"label":"prêteur","role":"DUTY_BEARER","quote":"Le prêteur"}],"logic":"UNKNOWN"}'
    assert validate(raw,'Le prêteur informe.')['actors']
    with pytest.raises(ValueError): validate(raw,'Autre texte')
