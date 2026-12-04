from legal.obligations.assertion_recovery import repair,historical,VALIDATOR
from legal.obligations.assertion_grouping import groups
from legal.obligations.assertion_comparison import compare,normalize
from legal.obligations.assertion_extractor import extract_candidate
from legal.obligations.extract import checksum
from test_r764_lot1 import C,TEXT,attempt
import hashlib

def test_repair():
    a=next(extract_candidate(dict(C,span_end=999),TEXT)); b=repair(a,TEXT)
    assert b['evidence_status']=='EXACT' and b['evidence'][0]['end']==len(TEXT)
    assert b==repair(a,TEXT) and a['evidence_status']=='UNVERIFIED'
    assert repair(a,TEXT+'x') is None
    assert len(list(groups([a,b],{})))==1

def test_ambiguous():
    t=TEXT+TEXT; a=next(extract_candidate(dict(C,source_checksum=checksum(t),span_end=999),t)); assert repair(a,t) is None

def test_historical():
    a=attempt('ACTOR_RESOLUTION','actors',dict(label='acteur')); a['input']['lot3']=False; a['raw_response']='raw'; a['status']='FAILED_VALIDATION'
    r=dict(validator_version=VALIDATOR,raw_sha256=hashlib.sha256(b'raw').hexdigest(),result=dict(a['result'],status='PARTIAL'))
    b,=historical(a,r,{'u':C},TEXT); assert b['provenance']['revalidated_status']=='PARTIAL'
    assert not list(historical(a,dict(r,raw_sha256='wrong'),{'u':C},TEXT))

def test_normalization():
    assert normalize('  L’État  ') == "l'état"
    assert normalize(['a','b'])!=normalize(['b','a'])
    assert normalize('au moins deux')!=normalize('deux')

def test_group_scope():
    a=next(extract_candidate(C,TEXT)); b=dict(a,assertion_id='other',obligation_id='other')
    assert compare(a,b)==['NOT_COMPARABLE']; assert len(list(groups([a,b],{})))==2

def test_role_logic():
    a=next(extract_candidate(dict(C,actor='acteur'),TEXT)); a=dict(a,dimension='ACTOR',value={'label':'acteur','role':'RECIPIENT','condition':'x'},provenance={'group_logic':'AND'})
    b=dict(a,assertion_id='other',value=dict(a['value'],role='DUTY_BEARER'),provenance={'group_logic':'OR'})
    assert set(compare(a,b))=={'ROLE_DIVERGENCE','LOGIC_DIVERGENCE'}
    assert list(groups([a,b],{}))==list(groups([b,a],{}))
