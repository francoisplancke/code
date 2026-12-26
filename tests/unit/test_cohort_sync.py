import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import admin
from legal.obligations import cohort_sync
from legal.obligations.extract import checksum
from scripts.import_cohort_obligations import loopback_url


def snapshot():
    record = json.dumps({'obligation': {'obligation_id': 'a'}})
    item = dict(obligation_id='a', record=record, fingerprint=checksum(record))
    return dict(format=cohort_sync.FORMAT, cohort_id='pilot', count=1,
                fingerprint=checksum(item['fingerprint']), items=[item])


def test_snapshot_rejects_modified_record():
    payload = snapshot()
    cohort_sync.validate_snapshot(payload, 'pilot')
    payload['items'][0]['record'] += ' '
    with pytest.raises(ValueError, match='Empreinte invalide'):
        cohort_sync.validate_snapshot(payload, 'pilot')


def test_api_serves_manifest_and_records_and_rejects_remote(monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setenv('DATABASE_DSN', 'placeholder')
    monkeypatch.setattr(admin.psycopg, 'connect', lambda *args, **kwargs: nullcontext(
        SimpleNamespace(execute=lambda *args: None)))
    mock = Mock(return_value=snapshot())
    monkeypatch.setattr(cohort_sync, 'read_cohort', mock)
    client = admin.app.test_client()
    assert client.get('/api/v1/cohorts/pilot/manifest').status_code == 200
    assert mock.call_args.args[1:] == ('pilot', False)
    assert client.get('/api/v1/cohorts/pilot/obligations').json['count'] == 1
    assert mock.call_args.args[1:] == ('pilot', True)
    assert client.get('/api/v1/cohorts', environ_base={'REMOTE_ADDR': '192.168.10.5'}).status_code == 403
    assert loopback_url('http://127.0.0.1:5501/') == 'http://127.0.0.1:5501'


def test_existing_row_with_same_content_is_reused():
    connection = Mock()
    connection.execute.return_value.fetchone.return_value = (True,)
    record = {'obligation_id': 'a'}
    assert not cohort_sync.merge_record(connection, 'legal_obligation', 'obligation_id', record,
                                        ('raw_output', 'updated_at', 'review_status'))
    assert connection.execute.call_count == 2


def test_push_sends_only_missing_records(monkeypatch):
    from contextlib import nullcontext

    from scripts import push_cohort_obligations as sender

    payload = snapshot()
    second = dict(payload['items'][0], obligation_id='b')
    payload['items'].append(second)
    monkeypatch.setattr(sender, 'list_cohorts', lambda conn: [{'cohort_id': 'pilot'}])
    monkeypatch.setattr(sender, 'read_cohort', lambda *args, **kwargs: payload)
    conn = Mock()
    conn.transaction.side_effect = nullcontext
    post = Mock(side_effect=[
        {'requested': ['pilot']}, {'missing': ['b']}, {'inserted': 1}, {'indexed': 1}
    ])
    assert sender.push(conn, post, 'wsl', None, True) == 0
    assert [call.args[0] for call in post.call_args_list] == ['plan', 'missing', 'import', 'index']
    assert all('record' not in item for item in post.call_args_list[1].args[1]['manifest']['items'])
    assert post.call_args_list[2].args[1]['records'] == {'b': second['record']}


def test_sync_receiver_checks_token_before_database(monkeypatch):
    import sync_receiver

    monkeypatch.setenv('LEGAL_SYNC_TOKEN', 'test-token')
    connect = Mock()
    monkeypatch.setattr(sync_receiver.psycopg, 'connect', connect)
    assert sync_receiver.app.test_client().post('/api/v1/sync/plan').status_code == 401
    connect.assert_not_called()
