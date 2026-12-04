from types import SimpleNamespace
from unittest.mock import Mock
from legal.obligations import attempts, cascade, cache


def test_raw_saved_before_storage(monkeypatch):
    conn=Mock(autocommit=True)
    conn.execute.return_value.fetchone.return_value=('texte',)
    monkeypatch.setattr(attempts,'_provider_config',lambda p: SimpleNamespace(model='m'))
    call=Mock(return_value='{"obligations":[]}')
    monkeypatch.setattr(attempts,'chat',call)
    def store(*a,**kw):
        assert any("status='RECEIVED'" in c.args[0] for c in conn.execute.call_args_list)
        assert kw['chat_fn']()=='{"obligations":[]}'
        return {'run_id':'r','outcome':'EMPTY','obligations':0}
    monkeypatch.setattr(attempts,'extract_and_store',store)
    _,r=attempts.run_attempt(conn,jurisdiction='EU',source_id='s',source_text='texte',provider='local')
    assert r['outcome']=='EMPTY' and call.call_count==1


def test_timeout_logged(monkeypatch):
    conn=Mock(autocommit=True)
    conn.execute.return_value.fetchone.return_value=('texte',)
    monkeypatch.setattr(attempts,'_provider_config',lambda p: SimpleNamespace(model='m'))
    monkeypatch.setattr(attempts,'chat',Mock(side_effect=TimeoutError('timed out')))
    _,r=attempts.run_attempt(conn,jurisdiction='EU',source_id='s',source_text='texte',provider='gemini')
    assert r['outcome']=='TIMEOUT'
    assert conn.execute.call_args.args[1][0]=='TIMEOUT'


def test_gemini_timeout_preserves_success(monkeypatch):
    monkeypatch.setattr(cascade,'_claim',lambda *a,**kw:True)
    update=Mock(); monkeypatch.setattr(cascade,'_update',update)
    monkeypatch.setattr(cache,'cached_attempt',Mock(side_effect=[([],{'outcome':'EMPTY'}),([],{'outcome':'PARTIAL','obligations':1}),([],{'outcome':'TIMEOUT'})]))
    r=cascade.process_source(Mock(),jurisdiction='EU',source_id='s',source_text='texte')
    assert r['status']=='NEEDS_REVIEW' and r['models']['deepseek']['obligations']==1
    assert r['models']['gemini']['outcome']=='TIMEOUT'
