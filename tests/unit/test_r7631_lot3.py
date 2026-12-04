import json
from types import SimpleNamespace
import pytest
from legal.obligations import constrained as c, constrained_runner as runner
from legal.obligations.specialized import plan
from test_r7631_lot2 import D, Conn
T=plan(D)[0][0]
def test_segments():
    text='  Premier.\n\nDeuxième. \n\n  Troisième.  '
    ss=c.segments(text)
    assert [s['text'] for s in ss]==['Premier.','Deuxième.','Troisième.']
    assert all(text[s['start']:s['end']]==s['text'] for s in ss)
@pytest.mark.parametrize('reason,ids,status',[('Le fabricant doit informer.',['S1'],'SUCCESS'),('', ['S1'],'PARTIAL'),('KNOWN_ALIAS',['S1'],'PARTIAL'),('Motif',['S9'],'FAILED_VALIDATION'),('Motif',[], 'FAILED_VALIDATION')])
def test_review(reason,ids,status):
    r=c.validate(json.dumps(dict(status='SUPPORTED',reason=reason,evidence_ids=ids)),T)
    assert r['status']==status
@pytest.mark.parametrize('ident,reason,quote,status',[('a','Motif','le fabricant informe le client.','SUCCESS'),('c1',None,D['text'],'PARTIAL'),('wrong','Motif',D['text'],'FAILED_VALIDATION')])
def test_legacy(ident,reason,quote,status):
    r=c.validate(json.dumps({'reviews':[dict(id=ident,status='SUPPORTED',reason=reason,quote=quote)]}),T,legacy=True)
    assert r['status']==status
    if ident=='a': assert len(r['repairs'])==2

def test_negative_cache(monkeypatch):
    class Cached(Conn):
        def fetchone(self): return ('id','FAILED_VALIDATION')
    monkeypatch.setattr(runner,'probe',lambda *a:pytest.fail('network'))
    r=runner.run(Cached(),T,SimpleNamespace(model='m',base_url='http://localhost/v1'),True)
    assert r['cache_hit'] and r['status']=='FAILED_VALIDATION'
def test_schema_no_id():
    assert set(c.schema(T)['properties'])=={'status','reason','evidence_ids'}
    assert c.schema(T)['additionalProperties'] is False

def test_runner(monkeypatch):
    monkeypatch.setattr(runner,'probe',lambda *a:dict(context=16384,input_tokens=100))
    def complete(cfg,msg,cap,schema):
        assert schema==c.schema(T)
        return json.dumps(dict(status='SUPPORTED',reason='Le fabricant informe le client.',evidence_ids=['S1'])),{'finish_reason':'stop'}
    monkeypatch.setattr(runner,'complete',complete)
    assert runner.run(Conn(),T,SimpleNamespace(model='m',base_url='http://localhost/v1'),True)['status']=='SUCCESS'
