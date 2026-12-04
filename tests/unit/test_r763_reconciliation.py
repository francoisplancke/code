import json
import pytest
from legal.obligations.reconciliation import validate,run

DATA={'text':'Le fabricant informe le client.','candidates':[{'id':'c1'},{'id':'c2'}],'concepts':[{'code':'FABRICANT'}]}
def proposal():
    return {'reviews':[{'id':i,'status':'SUPPORTED','reason':'test','quote':'Le fabricant informe le client.'} for i in ('c1','c2')], 'relations':[], 'actors':[], 'gaps':[], 'requests':[]}
def test_valid(): assert validate(json.dumps(proposal()),DATA)==proposal()
@pytest.mark.parametrize('kind',['missing','duplicate','quote','foreign','code','self'])
def test_invalid(kind):
    p=proposal()
    if kind=='missing': p['reviews'].pop()
    if kind=='duplicate': p['reviews'][1]['id']='c1'
    if kind=='quote': p['reviews'][0]['quote']='inventé'
    if kind=='foreign': p['reviews'][0]['id']='c9'
    if kind=='code': p['actors']=[{'id':'c1','label':'x','code':'UNKNOWN','role':'DUTY_BEARER','quote':'Le fabricant'}]
    if kind=='self': p['relations']=[{'a':'c1','b':'c1','relation':'EQUIVALENT','reason':'x','quote':'Le fabricant'}]
    with pytest.raises(ValueError): validate(json.dumps(p),DATA)

def test_cache_and_dry_run(monkeypatch):
    from types import SimpleNamespace
    from legal.obligations import reconciliation as m
    monkeypatch.setattr(m,'_provider_config',lambda p:SimpleNamespace(model='test',base_url='http://localhost:8080/v1'))
    monkeypatch.setattr(m,'chat',lambda *a,**k:pytest.fail('network'))
    class Conn:
        autocommit=True
        cached=None
        def execute(self,sql,args):
            assert 'INSERT' not in sql
            return SimpleNamespace(fetchone=lambda:self.cached)
    c=Conn()
    assert run(c,DATA)['status']=='WOULD_RECONCILE'
    c.cached=('old',)
    assert run(c,DATA,execute=True)['cache_hit']
