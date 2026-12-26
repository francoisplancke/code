"""Connexion PostgreSQL isolée par requête pour le catalogue Flask."""

from contextlib import contextmanager

import psycopg
from flask import g, has_request_context, request

from .postgres import PostgresDatabase


class FlaskPostgresConnection:
    """Expose les opérations utilisées par les moteurs de recherche."""

    def __init__(self, app, dsn):
        self.app = app
        self.dsn = dsn
        app.teardown_request(self.close)
        app.teardown_appcontext(self.close)

    def _connection(self):
        if 'catalogue_postgres' not in g:
            g.catalogue_postgres = PostgresDatabase(self.dsn, autocommit=True)
        return g.catalogue_postgres.connection

    def close(self, error=None):
        database = g.pop('catalogue_postgres', None)
        if database is not None:
            database.close()

    def _log_error(self, error):
        self.app.logger.error(
            'Erreur PostgreSQL type=%s sqlstate=%s endpoint=%s method=%s',
            type(error).__name__,
            error.sqlstate or '-',
            request.endpoint if has_request_context() else 'initialisation',
            request.method if has_request_context() else '-',
        )

    @contextmanager
    def cursor(self):
        try:
            with self._connection().cursor() as cursor:
                yield cursor
        except psycopg.Error as error:
            self._log_error(error)
            raise

    def transaction(self):
        return self._connection().transaction()
