import pytest
from legal.obligations.campaign import Source, classify_result, record


def test_digest_stable():
    assert Source('EU','id','é').digest == Source('EU','id','é').digest

@pytest.mark.parametrize('status', ['COMPLETED','NEEDS_REVIEW'])
def test_full_processing_not_legal_completeness(status):
    assert classify_result({'status':status},37)==('PROCESSED_FULL',37)

@pytest.mark.parametrize('status', ['FAILED','CREDIT_EXHAUSTED'])
def test_failure_not_covered(status):
    assert classify_result({'status':status},37)==('FAILED',0)

def test_skipped_requires_database_reconciliation():
    with pytest.raises(ValueError): classify_result({'status':'SKIPPED'},37)

class FakeConn:
    def __init__(self): self.query=None; self.params=None
    def execute(self,query,params): self.query=query; self.params=params

def test_record_does_not_overwrite_legal_assessment():
    conn=FakeConn(); record(conn,Source('FR','x','hello'),'PROCESSED_FULL',5)
    assert 'completeness_status=EXCLUDED' not in conn.query
    assert conn.params[5:7]==(5,5)

def test_record_rejects_fake_full_coverage():
    with pytest.raises(ValueError): record(FakeConn(),Source('FR','x','hello'),'PROCESSED_FULL',6)
