"""A failed LEGI lookup must leave the following HTTP requests usable."""

import importlib.util
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from psycopg.errors import UndefinedColumn

import search_interactive
from legal.db import flask_connection


def test_failed_article_lookup_does_not_poison_next_requests(monkeypatch, caplog):
    databases = []

    def connect(dsn, *, autocommit):
        assert autocommit is True
        cursor = Mock()
        cursor.description = [
            SimpleNamespace(name=name) for name in
            ('version_id', 'version_source_id', 'unite_id', 'contenu')
        ]
        cursor.fetchone.return_value = ('version', 'LEGIARTI_OK', 'unite', 'Article de test')
        cursor.fetchall.return_value = [('CODE',)]

        def execute(sql, params=None):
            if params == ('LEGIARTI_ERREUR',):
                raise UndefinedColumn('Erreur SQL de test')

        cursor.execute.side_effect = execute
        database = Mock()
        database.connection.cursor.return_value = nullcontext(cursor)
        database.connection.transaction.return_value = nullcontext()
        databases.append(database)
        return database

    def searcher(*, database, **kwargs):
        return SimpleNamespace(conn=database.connection, search=lambda *a, **k: [])

    monkeypatch.setattr(flask_connection, 'PostgresDatabase', connect)
    monkeypatch.setattr(search_interactive, 'LegiSearch', searcher)
    spec = importlib.util.spec_from_file_location('app_for_recovery_test', Path(__file__).parents[2] / 'app.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, 'render_template', lambda *args, **kwargs: 'OK')

    client = module.app.test_client()
    assert client.get('/article/LEGIARTI_ERREUR').status_code == 500
    assert client.get('/').status_code == 200
    assert client.get('/article/LEGIARTI_OK').status_code == 200
    assert 'sqlstate=42703 endpoint=view_article method=GET' in caplog.text
    # One connection for schema setup, then one per request.
    assert len(databases) == 4
    for database in databases:
        database.close.assert_called_once_with()
