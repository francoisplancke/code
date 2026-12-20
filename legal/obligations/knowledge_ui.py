"""Read-only development explorer for published knowledge and dossier revisions."""
import os
import re
from contextlib import contextmanager
from uuid import UUID

from flask import Blueprint, abort, current_app, render_template, request
from psycopg import Error, connect

from .assertion_schema import DIMENSIONS
from .conclusion_storage import inspect, load_groups
from .reconciliation import rows

bp = Blueprint('knowledge', __name__, url_prefix='/connaissances')
PAGE_SIZE = 25


@contextmanager
def database():
    dsn = os.getenv('DATABASE_DSN') or os.getenv('LEGAL_DSN')
    if not dsn:
        abort(503, 'Connexion PostgreSQL indisponible.')
    try:
        with connect(dsn) as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            yield conn
    except Error:
        current_app.logger.exception('Explorateur des connaissances indisponible')
        abort(503, 'Explorateur indisponible. Vérifiez la connexion et les migrations 023 à 026.')


def page_number():
    page = request.args.get('page', 1, type=int)
    if not 1 <= page <= 1000:
        abort(400, 'Page hors limites.')
    return page


def render(view, **values):
    return render_template('knowledge.html', view=view, active_corpus='knowledge', **values)


@bp.get('/')
def dossiers():
    page = page_number()
    query = request.args.get('q', '').strip()[:200]
    with database() as conn:
        results = rows(conn, """
            SELECT dossier_id, fingerprint, created_at, revision_count, classification, as_of
            FROM (
                SELECT DISTINCT ON (dossier_id) dossier_id, fingerprint, created_at,
                       count(*) OVER (PARTITION BY dossier_id) AS revision_count,
                       result->'comparison'->>'classification' AS classification,
                       result->>'as_of' AS as_of
                FROM legal_conclusion
                WHERE strpos(lower(dossier_id), lower(%s)) > 0 OR %s = ''
                ORDER BY dossier_id, created_at DESC, fingerprint
            ) latest
            ORDER BY created_at DESC, dossier_id
            LIMIT %s OFFSET %s
        """, (query, query, PAGE_SIZE + 1, (page - 1) * PAGE_SIZE))
    return render('dossiers', items=results[:PAGE_SIZE], filters={'q': query},
                  page=page, has_next=len(results) > PAGE_SIZE)


@bp.get('/revisions/<fingerprint>')
def revision(fingerprint):
    if not re.fullmatch(r'[a-f0-9]{64}', fingerprint):
        abort(404)
    with database() as conn:
        matches = rows(conn, 'SELECT dossier_id FROM legal_conclusion WHERE fingerprint=%s',
                       (fingerprint,))
        if not matches:
            abort(404)
        dossier_id = matches[0]['dossier_id']
        record = inspect(conn, dossier_id, fingerprint)[0]
        history = rows(conn, """
            SELECT fingerprint, created_at FROM legal_conclusion
            WHERE dossier_id=%s ORDER BY created_at DESC, fingerprint LIMIT 25
        """, (dossier_id,))
    return render('revision', record=record, dossier=record['result'], history=history)


@bp.get('/groupes')
def groups():
    page = page_number()
    filters = {field: request.args.get(field, '').strip()
               for field in ('jurisdiction', 'dimension', 'source', 'candidate')}
    if (filters['jurisdiction'] not in ('', 'EU', 'FR')
            or filters['dimension'] and filters['dimension'] not in DIMENSIONS
            or len(filters['source']) > 200):
        abort(400, 'Filtre de groupe invalide.')
    if filters['candidate']:
        try:
            filters['candidate'] = str(UUID(filters['candidate']))
        except ValueError:
            abort(400, 'Identifiant de candidat invalide.')
    conditions = {'jurisdiction': 'g.jurisdiction', 'dimension': 'g.dimension',
                  'source': 'g.source_id', 'candidate': 'g.obligation_id'}
    active = [(column, filters[field]) for field, column in conditions.items() if filters[field]]
    where = ' AND '.join(f'{column}=%s' for column, _ in active) or 'TRUE'
    args = [value for _, value in active] + [PAGE_SIZE + 1, (page - 1) * PAGE_SIZE]
    with database() as conn:
        results = rows(conn, f"""
            SELECT g.group_id, g.jurisdiction, g.source_id, g.dimension, g.obligation_id,
                   g.comparison_version, jsonb_array_length(g.result->'members') AS member_count
            FROM legal_assertion_group_current g
            WHERE {where}
            ORDER BY g.jurisdiction, g.source_id, g.dimension, g.group_id
            LIMIT %s OFFSET %s
        """, args)
        visible_ids = [str(g['group_id']) for g in results[:PAGE_SIZE]]
        fresh = load_groups(conn, visible_ids) if visible_ids else {}
    return render('groups', items=results[:PAGE_SIZE], filters=filters, dimensions=sorted(DIMENSIONS),
                  fresh=fresh, page=page, has_next=len(results) > PAGE_SIZE)


@bp.get('/groupes/<uuid:group_id>')
def group(group_id):
    with database() as conn:
        results = rows(conn, 'SELECT * FROM legal_assertion_group WHERE group_id=%s', (group_id,))
        if not results:
            abort(404)
        assertions = rows(conn, """
            SELECT a.assertion_id, a.value, a.evidence, a.evidence_status, a.provenance,
                   a.assertion_kind, a.assertion_version
            FROM legal_assertion_group_member m
            JOIN legal_obligation_assertion a USING (assertion_id)
            WHERE m.group_id=%s ORDER BY a.assertion_id
        """, (group_id,))
        fresh = bool(load_groups(conn, [str(group_id)]))
    return render('group', group=results[0], assertions=assertions, fresh=fresh)


def register_knowledge_routes(app):
    app.config['KNOWLEDGE_UI_ENABLED'] = os.getenv('LEGAL_KNOWLEDGE_UI') == '1'
    if app.config['KNOWLEDGE_UI_ENABLED']:
        app.register_blueprint(bp)
