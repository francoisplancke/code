from legal.obligations.assertion_extractor import extract_candidate
from legal.obligations.observation_assertions import project
from legal.obligations.extract import checksum
from legal.obligations.assertion_provenance import verify
from copy import deepcopy

TEXT='Ils sont affichés.'
C=dict(jurisdiction='FR',source_id='s',source_checksum=checksum(TEXT),obligation_id='u',run_id='r',action='afficher',modality='OBLIGATION',conditions=['a','b'],source_excerpt=TEXT,span_start=0,span_end=len(TEXT))

def attempt(op,key,item):
    scope={k:C[k] for k in ('jurisdiction','source_id','source_checksum')}
    return dict(**scope,operation=op,attempt_id='a',status='SUCCESS',input=dict(**scope,operation=op,lot3=True,text=TEXT,candidates=[C],provider='gemini',model='requested'),metadata={'model':'resolved'},result={'logic':'OR','accepted':{key:[dict(item,obligation_id='u',source_checksum=checksum(TEXT),evidence=[dict(start=0,end=len(TEXT),text=TEXT)])]}})

def test_extract():
    rows=list(extract_candidate(C,TEXT)); assert len(rows)==3
    assert rows==list(extract_candidate(C,TEXT))
    assert all(r['semantic_review_required'] and r['evidence_status']=='EXACT' for r in rows)
    assert next(r for r in rows if r['dimension']=='CONDITION')['value']==['a','b']

def test_stale_and_offsets():
    assert all(r['evidence_status']=='STALE_SOURCE' for r in extract_candidate(C,'changed'))
    assert verify(TEXT,checksum(TEXT),[dict(start=False,end=len(TEXT),text=TEXT)])=='UNVERIFIED'

def test_actor_bundle():
    a=attempt('ACTOR_RESOLUTION','actors',dict(label='acteur',role='DUTY_BEARER',condition='x'))
    r,=project(a,{'u':C},TEXT)
    assert r['value']['role']=='DUTY_BEARER' and r['value']['condition']=='x'
    assert r['provenance']['group_logic']=='OR' and r['provenance']['resolved_model']=='resolved'
    assert r['assertion_kind']=='PROPOSED'

def test_global_review_not_promoted():
    a=attempt('CANDIDATE_REVIEW','reviews',dict(status='SUPPORTED',reason='ok'))
    r,=project(a,{'u':C},TEXT)
    assert r['dimension']=='CANDIDATE_REVIEW' and r['assertion_kind']=='OBSERVATION'

def test_incompatible_and_invalid():
    a=attempt('CANDIDATE_REVIEW','reviews',dict(status='SUPPORTED',reason='ok'))
    assert not list(project(a,{'u':dict(C,action='changed')},TEXT))
    a['result']['accepted']['reviews'][0]['evidence'][0]['end']=1
    assert not list(project(a,{'u':C},TEXT))

def test_partial():
    a=attempt('ACTOR_RESOLUTION','actors',dict(label='acteur'))
    a['result']['partial']=a['result'].pop('accepted'); a['status']='PARTIAL'
    r,=project(a,{'u':C},TEXT); assert r['provenance']['section']=='partial'
