"""Read-only R7.5.0 obligation catalog routes. No LLM calls."""
from __future__ import annotations
from uuid import UUID
from flask import Blueprint, abort, current_app, render_template, request

bp = Blueprint('obligation_catalog', __name__)


def _db():
    import os
    import psycopg
    dsn = os.environ.get('LEGAL_DSN') or os.environ.get('DATABASE_DSN')
    if not dsn:
        raise RuntimeError('LEGAL_DSN or DATABASE_DSN required')
    return psycopg.connect(dsn)


from .catalog_query import _args, _where, _highlight

@bp.get('/obligations')
def catalog():
    from psycopg.rows import dict_row
    f=_args(request.args)
    where,params=_where(f)
    size=20
    sql=f'''SELECT s.obligation_id,s.jurisdiction,s.modality,s.review_status,s.confidence,
         s.actor_original,s.action,s.object,s.source_id,s.source_label,s.source_title,
         s.source_kind,s.source_date,
         {"ts_rank_cd(s.search_vector,websearch_to_tsquery('french',%s))" if f['q'] else '0.0'} AS rank
         FROM legal_obligation_search s WHERE {where}
         ORDER BY rank DESC,s.obligation_id LIMIT %s OFFSET %s'''
    values=([f['q']] if f['q'] else [])+params+[size+1,(f['page']-1)*size]
    try:
        with _db() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql,values)
            rows=cur.fetchall()
            cur.execute('SELECT code,label FROM legal_actor_ref ORDER BY label')
            actors=cur.fetchall()
    except Exception:
        current_app.logger.exception('Catalogue des obligations indisponible')
        return render_template('obligations.html',rows=[],actors=[],f=f,next_page=False,error=True,active_corpus='obligations'),503
    return render_template('obligations.html',rows=rows[:size],actors=actors,f=f,
                           next_page=len(rows)>size,error=False,active_corpus='obligations')


@bp.get('/obligations/<obligation_id>')
def detail(obligation_id):
    from psycopg.rows import dict_row
    try: UUID(obligation_id)
    except (ValueError,AttributeError): abort(404)
    sql='''SELECT o.*,s.source_id,s.source_label,s.source_title,s.source_kind,s.source_date,
        r.pipeline_version,r.extractor_kind,r.provider,r.model,r.status AS run_status,
        CASE WHEN o.jurisdiction='EU' THEN ep.text ELSE v.contenu END AS source_text,
        CASE WHEN o.jurisdiction='EU' THEN ep.celex ELSE NULL END AS celex
        FROM legal_obligation o
        LEFT JOIN legal_obligation_search s ON s.obligation_id=o.obligation_id
        JOIN legal_obligation_run r ON r.run_id=o.run_id
        LEFT JOIN eu_provision ep ON ep.provision_id=o.eu_provision_id
        LEFT JOIN version v ON v.id=o.legi_version_id
        WHERE o.obligation_id=%s'''
    try:
        with _db() as conn,conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql,(obligation_id,))
            item=cur.fetchone()
            if item:
                cur.execute('''SELECT a.actor_code,ref.label,a.method FROM legal_obligation_actor a
                    JOIN legal_actor_ref ref ON ref.code=a.actor_code
                    WHERE a.obligation_id=%s ORDER BY ref.label''',(obligation_id,))
                actors=cur.fetchall()
            else: actors=[]
    except Exception:
        current_app.logger.exception('Fiche obligation indisponible')
        abort(503)
    if not item: abort(404)
    before,match,after=_highlight(item['source_text'] or '',item['source_excerpt'],item['span_start'],item['span_end'])
    return render_template('obligation_detail.html',o=item,actors=actors,
        before=before,match=match,after=after,active_corpus='obligations')


def register_obligation_routes(app):
    app.register_blueprint(bp)
