import json
from types import SimpleNamespace
import pytest
from legal.obligations import specialized as s
from legal.llm.local_structured import complete
D=dict(jurisdiction='EU',source_id='s',source_checksum='hash',text='Le fabricant informe le client.',candidates=[dict(id='c1',obligation_id='a'),dict(id='c2',obligation_id='b')],concepts=[],ontology_version='v',matches=[dict(obligation_id_a='a',obligation_id_b='b')])
def test_plan():
    tasks,hints=s.plan(D)
    assert len(tasks)==9 and not hints
    assert all(len(t['candidates'])==1 for t in tasks if t['operation']=='CANDIDATE_REVIEW')
def test_history_remap():
    old={**D,'candidates':[dict(id='c9',obligation_id='a')]}
    h=[dict(input=old,attempt_id='old',result={'accepted':{'reviews':[{'id':'c9'}]}})]
    tasks,hints=s.plan(D,h,True)
    assert len(tasks)==8 and hints[0]['candidate']=='c1'
    assert len(s.plan(D,h)[0])==9
@pytest.mark.parametrize('status,quote,expected',[('SUPPORTED',D['text'],'SUCCESS'),('SUPPORTED','invented','FAILED_VALIDATION'),('SUPPORTED|QUESTIONABLE',D['text'],'FAILED_VALIDATION')])
def test_review(status,quote,expected):
    t=s.plan(D)[0][0]; raw=json.dumps({'reviews':[dict(id='c1',status=status,reason='Information',quote=quote)]})
    assert s.validate(raw,t)['status']==expected

def test_no_remote():
    with pytest.raises(ValueError): complete(SimpleNamespace(provider='deepseek',base_url='https://example.com'),[],10)
class Conn:
    autocommit=True
    def __init__(self): self.calls=[]
    def execute(self,q,args=()): self.calls.append((q,args)); return self
    def fetchone(self): return None
@pytest.mark.parametrize('n,expected',[(16000,'DEFERRED_CONTEXT'),(100,'SUCCESS')])
def test_budget(monkeypatch,n,expected):
    c=Conn(); t=s.plan(D)[0][0]; cfg=SimpleNamespace(model='m',base_url='http://localhost/v1')
    monkeypatch.setattr(s,'probe',lambda *a:dict(context=16384,input_tokens=n))
    calls=[]
    def fake(*a):
        calls.append(a); return json.dumps({'reviews':[dict(id='c1',status='SUPPORTED',reason='Information',quote=D['text'])]}),{'finish_reason':'stop'}
    monkeypatch.setattr(s,'complete',fake)
    assert s.run(c,t,cfg,True)['status']==expected
    assert len(calls)==(expected=='SUCCESS')
    if calls: assert calls[0][2]==768

def test_dry(monkeypatch):
    c=Conn(); t=s.plan(D)[0][0]; cfg=SimpleNamespace(model='m',base_url='http://localhost/v1')
    monkeypatch.setattr(s,'probe',lambda *a:pytest.fail('network'))
    assert s.run(c,t,cfg)['status']=='WOULD_RUN'
    assert not any('INSERT' in q for q,_ in c.calls)
