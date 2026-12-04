import json
import pytest
from legal.llm.json_recovery import decode
from legal.obligations.recovery import recover
D={'text':'Le fabricant informe le client.','candidates':[{'id':'c1'},{'id':'c2'}],'concepts':[{'code':'FABRICANT'}]}
P={'reviews':[{'id':'c1','status':'SUPPORTED','reason':'Information exigée','quote':D['text']}],'relations':[],'actors':[],'gaps':[{'action':'Obligation potentiellement omise','quote':D['text']}],'requests':[]}
@pytest.mark.parametrize('wrap',[lambda s:s,lambda s:'```json\n'+s+'\n```',lambda s:'Voici : '+s+' Merci.'])
def test_partial(wrap):
    r=recover(wrap(json.dumps(P)),D)
    assert r['status']=='PARTIAL' and r['missing_reviews']==['c2'] and len(r['accepted']['reviews'])==1 and not r['accepted']['gaps']
@pytest.mark.parametrize('raw',['{"x":1,"x":2}','{"x":','{} {}','{"x":NaN}'])
def test_bad(raw):
    with pytest.raises(ValueError): decode(raw)
def test_actor_enum():
    r=recover(json.dumps({'actors':[{'label':'Fabricant','role':'DUTY_BEARER|BENEFICIARY','quote':'Le fabricant'}],'logic':'AND|OR','reason':'...'}),D,'actor')
    assert r['status']=='FAILED_VALIDATION'
