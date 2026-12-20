from contextlib import nullcontext
from types import SimpleNamespace

from legal.obligations import extraction_queue as queue


def test_queue_interleaves_jurisdictions_then_uses_remaining_side(monkeypatch):
    monkeypatch.setattr(queue, 'new_sources', lambda conn, side, limit: {
        'EU': ['eu1'], 'FR': ['fr1', 'fr2', 'fr3'],
    }[side])
    assert queue.choose(None, 3) == ['eu1', 'fr1', 'fr2']


def test_queue_resumes_reserved_cohort_and_stops_after_timeout(monkeypatch):
    commands = []

    class Connection:
        autocommit = True

        def transaction(self):
            return nullcontext()

        def execute(self, sql, args=()):
            commands.append(sql)
            return SimpleNamespace(fetchone=lambda: (True,))

    monkeypatch.setattr(queue, 'pending_batch', lambda conn: ('bulk-existing',))
    monkeypatch.setattr(queue, 'pending_sources', lambda conn, cohort, limit: [
        {'jurisdiction': 'EU'}, {'jurisdiction': 'FR'},
    ])
    monkeypatch.setattr(queue, 'configuration', lambda provider: provider)
    monkeypatch.setattr(queue, 'bind_configuration', lambda conn, cohort, config, cap: None)

    def timeout(conn, item, config, cap):
        assert item['cohort_id'] == 'bulk-existing'
        return {'outcome': 'TIMEOUT'}

    monkeypatch.setattr(queue, 'execute_item', timeout)
    result = queue.run_queue(Connection(), 2, 2048, True)
    assert result['resumed']
    assert result['planned'] == {'EU': 1, 'FR': 1}
    assert result['outcomes'] == [{'outcome': 'TIMEOUT'}]
    assert 'pg_advisory_unlock' in commands[-1]


def test_stop_file_prevents_the_next_model_call(monkeypatch, tmp_path):
    stop = tmp_path / 'stop'
    monkeypatch.setattr(queue, 'STOP_FILE', stop)

    class Connection:
        autocommit = True

        def transaction(self):
            return nullcontext()

        def execute(self, sql, args=()):
            return SimpleNamespace(fetchone=lambda: (True,))

    monkeypatch.setattr(queue, 'pending_batch', lambda conn: ('bulk-existing',))
    monkeypatch.setattr(queue, 'pending_sources', lambda *args: [
        {'jurisdiction': 'EU'}, {'jurisdiction': 'FR'},
    ])
    monkeypatch.setattr(queue, 'configuration', lambda provider: provider)
    monkeypatch.setattr(queue, 'bind_configuration', lambda *args: None)

    def complete(conn, item, config, cap):
        assert item['jurisdiction'] == 'EU'
        stop.touch()
        return {'outcome': 'SUCCESS'}

    monkeypatch.setattr(queue, 'execute_item', complete)
    result = queue.run_queue(Connection(), 2, 2048, True)
    assert result['outcomes'] == [{'outcome': 'SUCCESS'}]
    assert result['stop_requested']
    assert queue.run_queue(Connection(), 2, 2048, True)['outcomes'] == []
