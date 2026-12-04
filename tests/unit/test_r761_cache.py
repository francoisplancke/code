from types import SimpleNamespace
from unittest.mock import Mock, MagicMock
import json, zipfile
import pytest
from legal.obligations import cache, knowledge


def config(model='m',url='http://localhost/v1'):
    return SimpleNamespace(provider='local',model=model,base_url=url)


def test_fingerprint_changes():
    f=lambda text='texte',c=config(),rev='1':cache.fingerprint('EU','s',text,c,rev)
    assert f()==f()
    assert len({f(),f('autre'),f(c=config('m2')),f(c=config(url='http://other')),f(rev='2')})==5


def test_hit_no_provider(monkeypatch):
    conn=Mock(autocommit=True)
    conn.execute.return_value.fetchone.side_effect=[('texte',),('a','r','SUCCESS',1)]
    conn.execute.return_value.fetchall.return_value=[('OBLIGATION','acteur','action',None,None,None,None)]
    monkeypatch.setattr(cache,'_provider_config',lambda *a:config())
    call=Mock(); monkeypatch.setattr(cache,'run_attempt',call)
    items,result=cache.cached_attempt(conn,jurisdiction='EU',source_id='s',source_text='texte',provider='local')
    assert result['cache_hit'] and result['run_id']=='r' and items[0].obligation['actor']=='acteur'
    call.assert_not_called()
    assert 'pg_advisory_unlock' in conn.execute.call_args.args[0]


@pytest.mark.parametrize('force',[False,True])
def test_miss_or_force(monkeypatch,force):
    conn=Mock(autocommit=True); conn.execute.return_value.fetchone.side_effect=[('texte',),None]
    monkeypatch.setattr(cache,'_provider_config',lambda *a:config())
    call=Mock(return_value=([],{'outcome':'EMPTY'})); monkeypatch.setattr(cache,'run_attempt',call)
    cache.cached_attempt(conn,jurisdiction='EU',source_id='s',source_text='texte',provider='local',force=force)
    assert len(call.call_args.kwargs['cache_key'])==64


def test_bundle_integrity(tmp_path):
    conn=MagicMock(); conn.execute.return_value.fetchall.return_value=[]; conn.execute.return_value.fetchone.return_value=None
    path=tmp_path/'bundle.zip'; knowledge.export_bundle(conn,path)
    assert all(not rows for rows in knowledge.read_bundle(path).values())
    with zipfile.ZipFile(path) as z: files={n:z.read(n) for n in z.namelist()}
    files['legal_obligation.jsonl']=b'{}\n'
    with zipfile.ZipFile(path,'w') as z:
        for n,b in files.items(): z.writestr(n,b)
    with pytest.raises(ValueError,match='checksum'): knowledge.read_bundle(path)
