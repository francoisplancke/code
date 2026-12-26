"""Authenticated receiver for WSL-initiated cohort synchronization."""
import argparse
import os
from secrets import compare_digest

import psycopg
from flask import Flask, abort, jsonify, request

from legal.obligations.cohort_sync import FORMAT, compare_manifest, receive_missing
from scripts.import_cohort_obligations import index_pending

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 64 * 1024 * 1024


@app.before_request
def authenticate():
    token = os.getenv('LEGAL_SYNC_TOKEN')
    if not token:
        abort(503, 'LEGAL_SYNC_TOKEN requis')
    authorization = request.headers.get('Authorization', '').encode()
    if not compare_digest(authorization, f'Bearer {token}'.encode()):
        abort(401)


@app.post('/api/v1/sync/<operation>')
def synchronize(operation):
    if operation not in ('plan', 'missing', 'import', 'index'):
        abort(404)
    dsn = os.getenv('DATABASE_DSN') or os.getenv('LEGAL_DSN')
    if not dsn:
        abort(503, 'Connexion de destination indisponible')
    try:
        payload = request.get_json()
        origin = payload['origin']
        if not isinstance(origin, str) or not origin.strip() or len(origin) > 200:
            raise ValueError('Identifiant d’origine invalide')
        if payload['format'] != FORMAT:
            raise ValueError('Format de synchronisation incompatible')
        with psycopg.connect(dsn, autocommit=True) as conn:
            conn.execute("SET TIME ZONE 'UTC'")
            if operation == 'plan':
                receipts = set(conn.execute(
                    'SELECT cohort_id,fingerprint FROM legal_cohort_import WHERE origin=%s', (origin,)
                ).fetchall())
                requested = [item['cohort_id'] for item in payload['cohorts']
                             if (item['cohort_id'], item['fingerprint']) not in receipts]
                result = {'requested': requested}
            elif operation == 'missing':
                _, missing = compare_manifest(conn, payload['manifest'])
                result = {'missing': missing}
            elif operation == 'import':
                result = receive_missing(conn, origin, payload['manifest'], payload['records'])
            else:
                result = {'indexed': index_pending(conn, origin)}
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        return jsonify(error=str(error)), 409
    except psycopg.Error as error:
        app.logger.warning('Synchronisation indisponible (%s)', type(error).__name__)
        return jsonify(error='Erreur PostgreSQL. Vérifier la connexion et les migrations.'), 503
    return jsonify(result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=5501)
    args = parser.parse_args()
    if not os.getenv('LEGAL_SYNC_TOKEN'):
        parser.error('LEGAL_SYNC_TOKEN requis')
    app.run(host=args.host, port=args.port, debug=False, use_reloader=False)
