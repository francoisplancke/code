from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

import pytest
from flask import Flask

from legal.obligations import knowledge_ui

ROOT = Path(__file__).resolve().parents[2]
FINGERPRINT = 'a' * 64
GROUP_ID = UUID('00000000-0000-0000-0000-000000000001')


@pytest.fixture
def client(monkeypatch):
    app = Flask(__name__, template_folder=str(ROOT / 'templates'))
    app.testing = True
    for endpoint in ('index', 'eu_search', 'obligation_catalog.catalog', 'stats_page', 'about_page'):
        app.add_url_rule('/stub/' + endpoint, endpoint, lambda: '')
    monkeypatch.setenv('LEGAL_KNOWLEDGE_UI', '1')
    knowledge_ui.register_knowledge_routes(app)

    @contextmanager
    def database():
        yield object()

    monkeypatch.setattr(knowledge_ui, 'database', database)
    return app.test_client()


def test_explorer_is_opt_in(monkeypatch):
    monkeypatch.delenv('LEGAL_KNOWLEDGE_UI', raising=False)
    app = Flask(__name__)
    knowledge_ui.register_knowledge_routes(app)
    assert app.test_client().get('/connaissances/').status_code == 404


def test_dossiers_filter_and_pagination(client, monkeypatch):
    def list_rows(conn, sql, args):
        assert args == ('pilote', 'pilote', 26, 0)
        return [dict(dossier_id='pilote', fingerprint=FINGERPRINT, classification='CORRESPONDENCE',
                     revision_count=1, as_of='2026-12-07')] * 26

    monkeypatch.setattr(knowledge_ui, 'rows', list_rows)
    response = client.get('/connaissances/?q=pilote')
    assert response.status_code == 200
    assert response.text.count('/connaissances/revisions/' + FINGERPRINT) == 25
    assert 'Suivant' in response.text


def test_groups_filters_and_freshness(client, monkeypatch):
    def list_rows(conn, sql, args):
        assert args == ['EU', 'ACTION', 26, 0]
        return [dict(group_id=GROUP_ID, jurisdiction='EU', dimension='ACTION',
                     source_id='source', member_count=1, comparison_version='v1')]

    monkeypatch.setattr(knowledge_ui, 'rows', list_rows)
    monkeypatch.setattr(knowledge_ui, 'load_groups', lambda conn, ids: {ids[0]: {}})
    response = client.get('/connaissances/groupes?jurisdiction=EU&dimension=ACTION')
    assert response.status_code == 200
    assert 'Courant à la lecture' in response.text
    assert client.get('/connaissances/groupes?candidate=invalide').status_code == 400


def test_group_exposes_historical_evidence_and_escapes_text(client, monkeypatch):
    def list_rows(conn, sql, args):
        if 'FROM legal_assertion_group_member' in sql:
            return [dict(assertion_id=GROUP_ID, value='publication', evidence=[
                dict(text='<script>alert(1)</script>', start=0, end=25)],
                evidence_status='EXACT', provenance={'provider': 'local'},
                assertion_kind='EXTRACTED', assertion_version='v1')]
        return [dict(group_id=GROUP_ID, source_id='source', jurisdiction='EU', dimension='ACTION',
                     comparison_version='v1', source_checksum='checksum', result={})]

    monkeypatch.setattr(knowledge_ui, 'rows', list_rows)
    monkeypatch.setattr(knowledge_ui, 'load_groups', lambda conn, ids: {})
    response = client.get(f'/connaissances/groupes/{GROUP_ID}')
    assert response.status_code == 200
    assert 'Historique ou périmé' in response.text
    assert '&lt;script&gt;' in response.text and '<script>' not in response.text


def test_revision_shows_cost_and_stale_status(client, monkeypatch):
    dossier = dict(dossier_id='pilote', as_of='2026-12-07', review_status='REVIEW_REQUIRED',
                   comparison=dict(classification='CORRESPONDENCE', rationale='Exemple'),
                   scope_reference='Exemple', benefits_and_risks='Exemple',
                   current=[], simplified=[], groups=[],
                   annual_cost=dict(basis='EUR', current=['30.00', '30.00'],
                                    simplified=['30.00', '30.00'], savings=['0.00', '0.00']))
    record = dict(fingerprint=FINGERPRINT, result=dossier, freshness='STALE', stale_groups=[])
    monkeypatch.setattr(knowledge_ui, 'rows', lambda *args: [
        dict(dossier_id='pilote', created_at='2026-12-07', fingerprint=FINGERPRINT)])
    monkeypatch.setattr(knowledge_ui, 'inspect', lambda *args: [record])
    response = client.get('/connaissances/revisions/' + FINGERPRINT)
    assert response.status_code == 200
    assert 'Sources ou groupes périmés' in response.text
    assert '30.00 à 30.00' in response.text
    assert client.get('/connaissances/revisions/invalide').status_code == 404
