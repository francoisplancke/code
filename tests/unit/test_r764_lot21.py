from legal.obligations.assertion_comparison import compare_v21
from legal.obligations.assertion_grouping import groups
from legal.obligations.assertion_extractor import extract_candidate
from test_r764_lot1 import C,TEXT


def actor(value,uid='a',**p):
    a=next(extract_candidate(C,TEXT))
    return dict(a,dimension='ACTOR',value=value,assertion_id=uid,provenance=p)


def test_string_object():
    codes,fields=compare_v21(actor('Autorité'),actor({'label':'autorité','role':'DUTY_BEARER'},'b'))
    assert 'ACTOR_IDENTITY_AGREEMENT' in codes and 'INFORMATION_ENRICHMENT' in codes
    assert 'VALUE_DIVERGENCE' not in codes and fields['role']['status']=='INFORMATION_ENRICHMENT'


def test_invalid_condition():
    codes,fields=compare_v21(actor({'label':'a','condition':'OBLIGATION'}),actor({'label':'a','condition':'x'},'b'))
    assert 'SCOPE_DIVERGENCE' not in codes and fields['condition']['a'] is None


def test_roles():
    codes,_=compare_v21(actor({'label':'a','role':'RECIPIENT'}),actor({'label':'a','role':'DUTY_BEARER'},'b'))
    assert 'ROLE_DIVERGENCE' in codes


def test_sets():
    a=actor({'label':'a'},operation='ACTOR_RESOLUTION',attempt_id='x',group_logic='AND')
    b=actor({'label':'b'},'b',operation='ACTOR_RESOLUTION',attempt_id='x',group_logic='AND')
    c=actor({'label':'a'},'c',operation='ACTOR_RESOLUTION',attempt_id='y',group_logic='OR')
    g,=groups([a,b,c],{})
    assert [(s['logic'],len(s['members'])) for s in g['result']['actor_sets']]==[('AND',2),('OR',1)]
    assert list(groups([a,b,c],{}))==list(groups([c,b,a],{}))


def test_concept_versions():
    v={'label':'a','normalization':{'status':'MAPPED','actor_code':'A'}}
    codes,_=compare_v21(actor(v,ontology_version='1'),actor(v,'b',ontology_version='2'))
    assert 'ONTOLOGY_CONCEPT_AGREEMENT' not in codes


def test_collective_logic():
    from legal.obligations.actor_comparability import actor_sets,compare_sets
    items=[actor({'label':label},str(i),operation='ACTOR_RESOLUTION',attempt_id=attempt,group_logic=logic) for i,(label,attempt,logic) in enumerate([('a','x','AND'),('b','x','AND'),('a','y','OR'),('b','y','OR')])]
    assert compare_sets(actor_sets(items))[0]['classification']=='LOGIC_DIVERGENCE'
    assert compare_sets(actor_sets(items[:-1]))[0]['classification']=='INSUFFICIENT_INFORMATION'


def test_different_labels_and_evidence():
    a=actor('a'); b=actor('b','b'); b['evidence_status']='UNVERIFIED'
    codes,_=compare_v21(a,b)
    assert 'ACTOR_IDENTITY_DIFFERENCE' in codes and 'DOCUMENTARY_UNVERIFIED' in codes


def test_scope_diagnostic():
    from legal.obligations.assertion_diagnostics import diagnostics
    a=actor('a'); a.update(dimension='DEADLINE',value='deux mois',evidence=[{'text':'Les arrêtés sont affichés.'}])
    assert {'EVIDENCE_SCOPE_INSUFFICIENT','DEADLINE_TRANSFER_RISK'} <= set(diagnostics(a,[a],'Publication deux mois avant. Les arrêtés sont affichés.'))
    a['evidence']=[{'text':'Les arrêtés sont publiés.'}]
    assert 'DEADLINE_TRANSFER_RISK' not in diagnostics(a,[a],'Les arrêtés sont publiés deux mois avant.')
