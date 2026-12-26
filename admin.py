"""Local read-only administration dashboard for legal data processing."""
from ipaddress import ip_address
import os
from pathlib import Path
import re
import shlex
from secrets import compare_digest, token_urlsafe
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from flask import Flask, abort, jsonify, redirect, render_template, request, url_for
import psycopg

from legal.obligations.reconciliation import rows
from legal.obligations import cohort_sync
from legal.obligations.extraction_queue import STOP_FILE

ROOT = Path(__file__).resolve().parent
PORT = 5001
PARIS = ZoneInfo('Europe/Paris')
app = Flask(__name__)
STOP_TOKEN = token_urlsafe(32)
app.config.update(TRUSTED_HOSTS=['127.0.0.1', 'localhost', '[::1]'])


@app.before_request
def restrict_access():
    try:
        loopback = ip_address(request.remote_addr or '').is_loopback
        host = urlsplit('//' + request.host).hostname
    except ValueError:
        abort(403)
    if not loopback or host not in {'localhost', '127.0.0.1', '::1'}:
        abort(403)


@app.after_request
def protect_response(response):
    response.headers['Cache-Control'] = 'no-store'
    response.headers['Content-Security-Policy'] = (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


@app.template_filter('paris')
def paris_time(value):
    return value.astimezone(PARIS).strftime('%d/%m/%Y %H:%M:%S %Z') if value else '—'


def running_scripts(proc=Path('/proc'), root=ROOT):
    """Report Python scripts from this checkout owned by the console user."""
    process_list = []
    try:
        entries = list(proc.iterdir())
    except OSError:
        return None
    for process in entries:
        if not process.name.isdecimal():
            continue
        try:
            if process.stat().st_uid != os.getuid():
                continue
            with (process / 'cmdline').open('rb') as stream:
                argv = stream.read(16384).decode(errors='replace').split('\0')
            if not re.fullmatch(r'python(?:\d+(?:\.\d+)?)?', Path(argv[0]).name):
                continue
            cwd = (process / 'cwd').resolve(strict=True)
            for i, arg in enumerate(argv[1:], 1):
                if arg in ('-m', '-c', '-'):
                    break
                if arg.startswith('-'):
                    continue
                path = (cwd / arg).resolve().relative_to(root)
                if path.suffix == '.py' and (path.parent == Path('scripts')
                                             or path.name in ('build.py', 'parse_legi_postgres.py')):
                    options = {}
                    for option in ('cohort', 'provider'):
                        flag = '--' + option
                        if flag in argv[i + 1:]:
                            value = argv[argv.index(flag, i + 1) + 1]
                            if re.fullmatch(r'[\w.-]{1,120}', value):
                                options[option] = value
                    process_list.append(dict(pid=int(process.name), script=str(path), **options))
                break
        except (OSError, ValueError, IndexError, RuntimeError):
            continue
    return sorted(process_list, key=lambda p: p['pid'])


PROGRESS = """
WITH providers AS (
    SELECT 'local' AS provider
    UNION
    SELECT provider FROM legal_extraction_attempt WHERE cohort_id=%s
)
SELECT p.provider, s.jurisdiction, s.stratum,
       count(*) AS total,
       count(*) FILTER (WHERE a.attempt_id IS NULL) AS pending,
       count(*) FILTER (WHERE a.status IN ('RUNNING','RECEIVED')) AS active,
       count(*) FILTER (WHERE a.finished_at IS NOT NULL) AS finished,
       count(*) FILTER (WHERE a.status IN ('SUCCESS','PARTIAL','EMPTY')) AS usable,
       count(*) FILTER (WHERE a.status IN ('FAILED_VALIDATION','FAILED','TIMEOUT')) AS failed,
       coalesce(sum(a.candidate_count),0) AS candidates
FROM legal_extraction_cohort_source s CROSS JOIN providers p
LEFT JOIN legal_extraction_attempt a
  ON (a.cohort_id,a.jurisdiction,a.source_id,a.provider)
   = (s.cohort_id,s.jurisdiction,s.source_id,p.provider)
WHERE s.cohort_id=%s AND (p.provider <> 'qwen' OR s.benchmark)
GROUP BY p.provider,s.jurisdiction,s.stratum
ORDER BY p.provider,s.jurisdiction,s.stratum
"""

HISTORY = """
SELECT a.attempt_id, a.provider, a.jurisdiction, a.source_id, a.status,
       a.started_at, a.finished_at, a.candidate_count,
       a.response_metadata->>'latency_ms' AS latency_ms,
       coalesce(a.error_type, a.validation->'rejections'->0->>'reason') AS reason
FROM legal_extraction_attempt a
WHERE a.cohort_id=%s
ORDER BY a.started_at DESC,a.attempt_id LIMIT 50
"""

FAILURES = """
SELECT coalesce(a.error_type, a.validation->'rejections'->0->>'reason', a.status) AS reason,
       coalesce(a.response_metadata->>'finish_reason','—') AS finish_reason,
       count(*) AS total
FROM legal_extraction_attempt a
WHERE a.cohort_id=%s AND a.status IN ('FAILED_VALIDATION','FAILED','TIMEOUT')
GROUP BY 1,2 ORDER BY count(*) DESC,1,2 LIMIT 15
"""


def load_dashboard(dsn, selected):
    with psycopg.connect(dsn, connect_timeout=3) as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        conn.execute("SET LOCAL statement_timeout = '4s'")
        migration_ready = conn.execute(
            "SELECT to_regclass('legal_extraction_cohort_source') IS NOT NULL"
        ).fetchone()[0]
        if not migration_ready:
            return dict(error='Apply migration 027 to display campaign data.')
        cohorts = rows(conn, """
            SELECT cohort_id FROM legal_extraction_cohort
            ORDER BY created_at DESC,cohort_id LIMIT 100
        """)
        if not selected and cohorts:
            selected = cohorts[0]['cohort_id']
        progress = rows(conn, PROGRESS, (selected, selected)) if selected else []
        history = rows(conn, HISTORY, (selected,)) if selected else []
        failures = rows(conn, FAILURES, (selected,)) if selected else []
        catalog = rows(conn, """
            SELECT jurisdiction, count(*) AS candidates,
                   count(*) FILTER (WHERE review_status='NEEDS_REVIEW') AS needs_review
            FROM legal_obligation GROUP BY jurisdiction ORDER BY jurisdiction
        """)
        imports = []
        if conn.execute("SELECT to_regclass('legal_cohort_import') IS NOT NULL").fetchone()[0]:
            imports = rows(conn, """
                SELECT origin, cohort_id, obligation_count, imported_at, indexed_at
                FROM legal_cohort_import
                ORDER BY imported_at DESC, cohort_id LIMIT 20
            """)
    totals = {}
    for entry in progress:
        total = totals.setdefault(entry['provider'],
                                  dict.fromkeys(('total', 'pending', 'active', 'finished', 'usable',
                                                 'failed', 'candidates'), 0))
        for key in total:
            total[key] += entry[key]
    return dict(cohorts=cohorts, selected=selected, progress=progress, history=history,
                failures=failures, catalog=catalog, totals=totals, imports=imports)


@app.get('/api/v1/cohorts')
@app.get('/api/v1/cohorts/<cohort>/manifest')
@app.get('/api/v1/cohorts/<cohort>/obligations', defaults={'include_records': True})
def cohort_api(cohort=None, include_records=False):
    dsn = os.getenv('DATABASE_DSN') or os.getenv('LEGAL_DSN')
    if not dsn:
        abort(503, 'PostgreSQL connection is unavailable.')
    try:
        with psycopg.connect(dsn, connect_timeout=3) as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            conn.execute("SET LOCAL TIME ZONE 'UTC'")
            conn.execute("SET LOCAL statement_timeout = '30s'")
            if cohort is None:
                result = dict(format=cohort_sync.FORMAT, cohorts=cohort_sync.list_cohorts(conn))
            else:
                result = cohort_sync.read_cohort(conn, cohort, include_records)
    except psycopg.Error as error:
        app.logger.warning('Cohort API unavailable (%s)', type(error).__name__)
        abort(503, 'Cohort API unavailable. Check PostgreSQL and migration 031.')
    if result is None:
        abort(404)
    return jsonify(result)


@app.post('/queue/stop')
def request_queue_stop():
    if not compare_digest(request.form.get('token', '').encode(), STOP_TOKEN.encode()):
        abort(403)
    try:
        STOP_FILE.parent.mkdir(parents=True, exist_ok=True)
        with STOP_FILE.open('x'):
            pass
    except FileExistsError:
        pass
    except OSError:
        abort(503, 'Cannot write the queue stop file.')
    return redirect(url_for('dashboard', cohort=request.form.get('cohort', '')[:200],
                            live=request.form.get('live', '1'), _anchor='workers'), code=303)


@app.get('/')
def dashboard():
    selected = request.args.get('cohort', '').strip()
    if len(selected) > 200:
        abort(400)
    dsn = os.getenv('DATABASE_DSN') or os.getenv('LEGAL_DSN')
    data = dict(error='Set DATABASE_DSN or LEGAL_DSN to view campaign data.')
    if dsn:
        try:
            data = load_dashboard(dsn, selected)
        except psycopg.Error as error:
            app.logger.warning('Admin database unavailable (%s)', type(error).__name__)
            data = dict(error='Campaign data unavailable. Check the database connection and migrations.')
    cohort = data.get('selected')
    command = None
    if cohort:
        command = ('PYTHONPATH=. python scripts/extraction_benchmark.py run --cohort '
                   + shlex.quote(cohort) + ' --provider local --limit 30')
    overview = None
    if not data.get('error'):
        local = data['totals'].get('local', {})
        overview = {
            'catalogue': sum(row['candidates'] for row in data['catalog']),
            'finished': local.get('finished', 0),
            'total': local.get('total', 0),
            'failed': local.get('failed', 0),
            'candidates': local.get('candidates', 0),
        }
    return render_template('admin.html', data=data, processes=running_scripts(),
                           live=request.args.get('live', '1') != '0', command=command, overview=overview,
                           stop_requested=STOP_FILE.exists(), stop_token=STOP_TOKEN)


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=PORT, debug=False, use_reloader=False)
