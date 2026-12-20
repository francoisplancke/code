import json

import pytest

from legal.llm.benchmark_transport import configuration, parse_body, request_body
from legal.llm.providers import LLMConfig
from legal.obligations import extraction_benchmark as benchmark
from legal.obligations.extract import checksum


def attempt(body, *, provider='qwen', metadata=None, raw=None):
    text = 'Les opérateurs conservent les résultats pendant cinq ans.'
    return dict(attempt_id=provider, provider=provider, recorded_status='SUCCESS', status='SUCCESS',
                raw_response=raw, response_body=body, response_metadata=metadata or {},
                error_type=None, source_checksum=checksum(text), source_text=text)


def candidate_text():
    return json.dumps({'obligations': [{
        'modality': 'OBLIGATION', 'actor': 'opérateurs', 'action': 'conserver',
        'source_excerpt': 'Les opérateurs conservent les résultats pendant cinq ans.',
        'deadline': 'cinq ans', 'object': 'résultats', 'conditions': [], 'exceptions': [],
        'frequency': None, 'threshold': None, 'territorial_scope': None, 'temporal_scope': None,
    }]})


def test_archive_replay_recovers_response_body_and_keeps_rejections():
    good = json.loads(candidate_text())['obligations'][0]
    raw = json.dumps({'obligations': [good, {'action': 'invention'}]})
    body = json.dumps({'choices': [{'message': {'content': raw}, 'finish_reason': 'stop'}]})
    version = benchmark.validate_attempt(attempt(body, metadata={'http_status': 200}))
    assert version['diagnostics']['rejected'] == 1
    assert version['candidates'][0]['deadline'] == 'cinq ans'
    assert version['raw_checksum'] == checksum(raw)


def test_policies_can_replay_same_attempts_and_exclude_truncation():
    raw = candidate_text()
    local = benchmark.validate_attempt(attempt(None, provider='local', raw=raw))
    qwen = benchmark.validate_attempt(attempt(None, raw=raw))
    versions = [qwen, local]
    assert [d['reason'] for d in benchmark.select('union', versions)] == ['RETAINED', 'EXACT_DUPLICATE']
    assert [d['reason'] for d in benchmark.select('qwen', versions)] == ['PROVIDER_EXCLUDED', 'RETAINED']
    truncated = benchmark.validate_attempt(attempt(None, raw=raw, metadata={'finish_reason': 'length'}))
    assert benchmark.select('qwen', [truncated])[0]['reason'] == 'INVALID_RESPONSE'


def test_direct_qwen_transport_and_usage(monkeypatch):
    monkeypatch.setenv('QWEN_API_KEY', 'fake')
    monkeypatch.delenv('LEGAL_LLM_QWEN_URL', raising=False)
    config = configuration('qwen')
    assert config.base_url == 'https://dashscope-intl.aliyuncs.com/compatible-mode/v1'
    payload = request_body(config, [], 512)
    assert payload == dict(model='qwen3.7-flash', messages=[], temperature=0, max_tokens=512)
    assert 'fake' not in json.dumps(payload)
    _, meta = parse_body('{"model":"qwen","choices":[{"message":{"content":"{}"}}],"usage":{"cost":0.001}}')
    assert meta['usage']['cost'] == 0.001


def test_qwen_uses_workspace_url_and_rejects_other_hosts(monkeypatch):
    monkeypatch.setenv('QWEN_API_KEY', 'fake')
    workspace = 'https://workspace.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1'
    monkeypatch.setenv('LEGAL_LLM_QWEN_URL', workspace)
    assert configuration('qwen').base_url == workspace
    monkeypatch.setenv('LEGAL_LLM_QWEN_URL', 'https://openrouter.ai/api/v1')
    with pytest.raises(ValueError, match='Alibaba Model Studio'):
        configuration('qwen')


def test_benchmark_score_excludes_unpaired_reviews_and_reports_usage():
    data = {'pairs': [{'answers': [{'answer_id': 'a'}, {'answer_id': 'b'}]}],
            'key': {
                'a': dict(provider='local', usage=None, latency_ms=300, status='SUCCESS', model='local'),
                'b': dict(provider='qwen', usage={'cost': .0003}, latency_ms=400, status='SUCCESS', model='qwen'),
            }}
    judgment = dict(tp=2, fp=1, fn=0, deadline_correct=1, deadline_total=1, review_seconds=30)
    assert benchmark.score(data, {'a': judgment})['reviewed_pairs'] == 0
    score = benchmark.score(data, {'a': judgment, 'b': judgment})
    assert score['providers']['qwen']['precision'] == 2 / 3
    assert score['operational']['local']['usage']['cost']['sum'] is None
    assert score['operational']['qwen']['usage']['cost']['sum'] == .0003


def test_attempt_claim_and_archive_precede_validation(monkeypatch):
    from types import SimpleNamespace

    events = []
    raw = candidate_text()
    response = json.dumps({'choices': [{'message': {'content': raw}, 'finish_reason': 'stop'}]})
    item = dict(cohort_id='cohort', jurisdiction='EU', source_id='source',
                source_text='test', source_checksum=checksum('test'))

    class Connection:
        autocommit = True

        def execute(self, sql, args):
            if 'INSERT INTO legal_extraction_attempt' in sql:
                events.append('claim')
            if 'SET response_body' in sql:
                assert args[0] == response
                events.append('archive')
            return SimpleNamespace(rowcount=1)

    def send(config, payload):
        events.append('request')
        return 200, response

    def store(conn, **kwargs):
        assert kwargs['chat_fn']() == raw
        events.append('validate')
        return {'outcome': 'SUCCESS'}

    monkeypatch.setattr(benchmark, 'source_text', lambda *args: 'test')
    monkeypatch.setattr(benchmark, 'send', send)
    monkeypatch.setattr(benchmark, 'extract_and_store', store)
    result = benchmark.execute_item(Connection(), item, LLMConfig('local', 'local', 'http://localhost', None), 512)
    assert result['outcome'] == 'SUCCESS'
    assert events == ['claim', 'request', 'archive', 'validate']


def test_replay_repairs_only_explicit_null_lists_and_preserves_original_response():
    good = json.loads(candidate_text())['obligations'][0]
    repairable = dict(good, conditions=None, exceptions=None)
    bad_type = dict(good, conditions='condition')
    missing = {key: value for key, value in good.items() if key != 'exceptions'}
    bad_quote = dict(repairable, source_excerpt='Une citation absente')
    raw = json.dumps({'obligations': [repairable, bad_type, missing, bad_quote]})
    archived = attempt(None, raw=raw)

    result = benchmark.validate_attempt(archived)

    assert archived['raw_response'] == raw
    assert result['raw_checksum'] == checksum(raw)
    assert result['validator_version'] == 'r766-validator-v2'
    assert len(result['candidates']) == 1
    assert result['candidates'][0]['conditions'] == result['candidates'][0]['exceptions'] == []
    assert result['diagnostics']['normalizations'] == [
        {'index': 0, 'field': field, 'rule': 'NULL_TO_EMPTY_LIST'}
        for field in ('conditions', 'exceptions')
    ]
    assert [r['index'] for r in result['diagnostics']['rejections']] == [1, 2, 3]


def test_live_extraction_retains_strict_list_validation():
    from legal.obligations.extract import llm_extract

    candidate = json.loads(candidate_text())['obligations'][0]
    raw = json.dumps({'obligations': [dict(candidate, conditions=None)]})
    observations, _ = llm_extract(candidate['source_excerpt'], lambda *args, **kwargs: raw)
    assert observations == []


def test_local_accepts_explicit_network_endpoint(monkeypatch):
    endpoint = 'http://192.168.10.5:8080/v1'
    monkeypatch.delenv('LEGAL_LLM_LOCAL_URL', raising=False)
    monkeypatch.setenv('LEGAL_LLM_BASE_URL', endpoint)
    with pytest.raises(ValueError, match='LEGAL_LLM_LOCAL_URL'):
        configuration('local')
    monkeypatch.setenv('LEGAL_LLM_LOCAL_URL', endpoint)
    assert configuration('local').base_url == endpoint
    monkeypatch.setenv('LEGAL_LLM_LOCAL_URL', 'http://user:secret@192.168.10.5:8080/v1')
    with pytest.raises(ValueError, match='sans identifiants'):
        configuration('local')
