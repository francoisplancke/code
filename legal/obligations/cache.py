"""Exact, durable cache for complete provider observations; no new run on a hit."""
import json
import os
from types import SimpleNamespace
from .extract import checksum, SYSTEM_PROMPT, PROMPT_VERSION
from .attempts import VERSION, run_attempt
from legal.llm.providers import _provider_config


def fingerprint(jurisdiction, source_id, text, config, revision):
    payload = [jurisdiction, str(source_id), checksum(text), config.provider,
               config.model, checksum(config.base_url), revision, VERSION,
               PROMPT_VERSION, checksum(SYSTEM_PROMPT), 'Texte source:\n', 0.0,
               'r761-cache-v1']
    return checksum(json.dumps(payload, ensure_ascii=False, separators=(',', ':')))


def cached_attempt(conn, *, jurisdiction, source_id, source_text, provider, retry_of=None, force=False, cache_only=False):
    if not conn.autocommit:
        raise ValueError('cache requires autocommit')
    # Resolve configuration without requiring a paid key for a cache hit.
    env = dict(os.environ)
    for name in ('OPENAI_API_KEY', 'DEEPSEEK_API_KEY', 'GEMINI_API_KEY'):
        env.setdefault(name, 'cache-lookup-only')
        if not env[name]: env[name] = 'cache-lookup-only'
    try:
        config = _provider_config(provider, env)
    except Exception:
        if cache_only: raise LookupError("cache configuration unavailable")
        return run_attempt(conn,jurisdiction=jurisdiction,source_id=source_id,source_text=source_text,provider=provider,retry_of=retry_of)
    revision = env.get('LEGAL_LLM_'+provider.upper()+'_REVISION', '')
    key = fingerprint(jurisdiction, source_id, source_text, config, revision)
    table, ident, col = ('eu_provision','provision_id','text') if jurisdiction=='EU' else ('version','id','contenu')
    if jurisdiction not in ('EU','FR') or not source_text.strip() or len(source_text)>12000:
        raise ValueError('invalid source')
    row = conn.execute(f'SELECT {col} FROM {table} WHERE {ident}=%s',(source_id,)).fetchone()
    if not row or row[0]!=source_text: raise ValueError('source revision unavailable')
    lock = int.from_bytes(bytes.fromhex(key[:16]), 'big', signed=True)
    conn.execute('SELECT pg_advisory_lock(%s)', (lock,))
    try:
        if not force:
            row = conn.execute('''SELECT a.attempt_id,a.run_id,a.status,a.candidate_count
                FROM legal_extraction_attempt a JOIN legal_obligation_run r USING(run_id)
                WHERE a.cache_key=%s AND a.status IN ('SUCCESS','EMPTY')
                AND a.raw_response IS NOT NULL AND r.status='SUCCEEDED'
                ORDER BY a.finished_at DESC,a.attempt_id LIMIT 1''',(key,)).fetchone()
            if row:
                fields=('modality','actor','action','object','deadline','frequency','threshold')
                rows=conn.execute('SELECT '+','.join(fields)+' FROM legal_obligation WHERE run_id=%s',(row[1],)).fetchall()
                if len(rows)!=row[3]: raise RuntimeError('inconsistent cached candidate count')
                return [SimpleNamespace(obligation=dict(zip(fields,x))) for x in rows], dict(attempt_id=str(row[0]),run_id=str(row[1]),outcome=row[2],obligations=row[3],cache_hit=True)
        if cache_only: raise LookupError("no compatible cached extraction")
        return run_attempt(conn,jurisdiction=jurisdiction,source_id=source_id,source_text=source_text,provider=provider,retry_of=retry_of,cache_key=key)
    finally:
        conn.execute('SELECT pg_advisory_unlock(%s)', (lock,))
