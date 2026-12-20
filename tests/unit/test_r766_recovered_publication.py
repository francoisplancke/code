from contextlib import nullcontext
from types import SimpleNamespace
from uuid import uuid4

import pytest

from legal.obligations import recovered_publication as publication
from legal.obligations.extract import checksum

SOURCE = 'L’opérateur conserve les résultats.'
FINGERPRINT = 'a' * 64


def version():
    value = dict(actor='opérateur', modality='OBLIGATION', action='conserver', object='résultats',
                 conditions=[], exceptions=[], deadline=None, frequency=None, threshold=None,
                 territorial_scope=None, temporal_scope=None, source_excerpt=SOURCE,
                 span_start=0, span_end=len(SOURCE))
    return dict(fingerprint=FINGERPRINT, attempt_id=uuid4(), jurisdiction='EU', source_id='source',
                source_text=SOURCE, source_checksum=checksum(SOURCE), provider='local',
                model='local', prompt_version='v1', result=dict(candidates=[value], diagnostics=dict(
                    candidates=2, rejections=[{'index': 0}],
                    normalizations=[{'index': 1, 'field': 'conditions', 'rule': 'NULL_TO_EMPTY_LIST'}])))


class Connection:
    def __init__(self):
        self.source = SOURCE
        self.existing = None
        self.links = {}
        self.inserted = []

    def transaction(self):
        return nullcontext()

    def execute(self, sql, args=()):
        if 'FROM eu_provision' in sql:
            value = (self.source,)
        elif 'SELECT obligation_id FROM legal_extraction_recovered_publication' in sql:
            value = self.links.get(args)
        elif 'FROM legal_obligation o' in sql:
            value = (self.existing,) if self.existing else None
        elif 'INSERT INTO legal_extraction_recovered_publication' in sql:
            self.links[args[:2]] = (args[2],)
            value = None
        else:
            if 'INSERT INTO legal_obligation\n' in sql:
                self.inserted.append(args)
            value = None
        return SimpleNamespace(fetchone=lambda: value)


@pytest.fixture
def reviewed(monkeypatch):
    data = version()
    monkeypatch.setattr(publication, 'rows', lambda conn, sql, args: (
        [] if 'SELECT candidate_index' in sql else [data]))
    conn = Connection()
    sheet = publication.review_sheet(conn, 'pilote')
    assert sheet['sources']['EU/source'] == SOURCE
    assert sheet['candidates'][0]['normalizations'][0]['index'] == 1
    sheet['reviewer'] = 'Relecteur'
    sheet['candidates'][0].update(approved=True, note='Citation relue', value={'action': 'injectée'})
    return conn, sheet


def test_publish_is_explicit_reads_stored_value_and_replays(reviewed):
    conn, sheet = reviewed
    preview = publication.publish(conn, sheet, False)
    assert preview['results'][0]['status'] == 'WOULD_INSERT'
    assert not conn.links
    result = publication.publish(conn, sheet, True)
    assert result['results'][0]['status'] == 'INSERTED'
    assert 'conserver' in conn.inserted[0]
    assert 'injectée' not in conn.inserted[0]
    assert conn.inserted[0][-1] == 'NEEDS_REVIEW'
    assert publication.publish(conn, sheet, True)['results'][0]['status'] == 'ALREADY_PUBLISHED'
    assert len(conn.inserted) == 1


def test_existing_candidate_is_reused_and_changed_source_is_rejected(reviewed):
    conn, sheet = reviewed
    conn.existing = uuid4()
    result = publication.publish(conn, sheet, True)
    assert result['results'][0]['status'] == 'REUSES_EXISTING'
    assert result['results'][0]['obligation_id'] == str(conn.existing)
    assert not conn.inserted
    conn.source = 'Texte modifié'
    with pytest.raises(ValueError, match='Source modifiée'):
        publication.publish(conn, sheet, True)


def test_empty_review_rejected(reviewed):
    conn, sheet = reviewed
    sheet['candidates'][0]['approved'] = False
    with pytest.raises(ValueError, match='au moins un candidat'):
        publication.publish(conn, sheet, True)


def test_exploratory_publication_does_not_require_a_review(reviewed, monkeypatch):
    conn, _ = reviewed
    execute = conn.execute

    def execute_with_cohort(sql, args=()):
        if 'FROM legal_extraction_cohort' in sql:
            return SimpleNamespace(fetchone=lambda: (1,))
        if 'INSERT INTO legal_extraction_recovered_publication' in sql:
            assert args[3:5] == (None, None)
            assert args[-1] == 'EXPLORATORY'
        return execute(sql, args)

    monkeypatch.setattr(conn, 'execute', execute_with_cohort)
    result = publication.publish(conn, {'cohort': 'pilote'}, True, exploratory=True)
    assert result['results'][0]['status'] == 'INSERTED'
    assert conn.inserted[0][-1] == 'NEEDS_REVIEW'
    result = publication.publish(conn, {'cohort': 'pilote'}, True, exploratory=True)
    assert result['results'][0]['status'] == 'ALREADY_PUBLISHED'
