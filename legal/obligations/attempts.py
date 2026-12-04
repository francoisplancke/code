"""Independent durable provider observations. No network inside a DB transaction."""
import json
import uuid
from .extract import checksum, SYSTEM_PROMPT, PROMPT_VERSION, llm_extract
from .storage import extract_and_store
from legal.llm.providers import _provider_config, chat

VERSION = 'r7.6.0-v1'


def run_attempt(conn, *, jurisdiction, source_id, source_text, provider, retry_of=None, cache_key=None):
    if not conn.autocommit:
        raise ValueError('attempt journal requires autocommit connection')
    if jurisdiction not in ('EU','FR') or not source_text.strip() or len(source_text)>12000:
        raise ValueError('invalid source')
    table, ident, content = ('eu_provision','provision_id','text') if jurisdiction=='EU' else ('version','id','contenu')
    row = conn.execute(f'SELECT {content} FROM {table} WHERE {ident}=%s', (source_id,)).fetchone()
    if row is None or row[0]!=source_text:
        raise ValueError('source differs from canonical database')
    aid = uuid.uuid4()
    conn.execute('''INSERT INTO legal_extraction_attempt
      (attempt_id,jurisdiction,source_id,source_checksum,provider,pipeline_version,prompt_version,prompt_checksum,retry_of,cache_key,status)
      VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'RUNNING')''',
      (aid,jurisdiction,source_id,checksum(source_text),provider,VERSION,PROMPT_VERSION,checksum(SYSTEM_PROMPT),retry_of,cache_key))
    try:
        config = _provider_config(provider)
        conn.execute('UPDATE legal_extraction_attempt SET model=%s WHERE attempt_id=%s',(config.model,aid))
        response = chat([{'role':'system','content':SYSTEM_PROMPT},{'role':'user','content':'Texte source:\n'+source_text}],config=config,temperature=0.0)
        conn.execute("UPDATE legal_extraction_attempt SET raw_response=%s,status='RECEIVED' WHERE attempt_id=%s",(response,aid))
        replay = lambda *a, **kw: response
        items,_ = llm_extract(source_text,replay)
        result = extract_and_store(conn,jurisdiction=jurisdiction,source_id=source_id,source_text=source_text,mode='llm',chat_fn=replay,provider=provider,model=config.model,attempt_id=aid)
        return items, {'attempt_id':str(aid),'run_id':result['run_id'],'outcome':result['outcome'],'obligations':result['obligations']}
    except Exception as exc:
        if type(exc).__module__.startswith("psycopg"):
            raise
        from .cascade import is_credit_error
        from .schema import ObligationValidationError
        status = 'TIMEOUT' if isinstance(exc,TimeoutError) or 'timed out' in str(exc).lower() else 'FAILED_VALIDATION' if isinstance(exc,(json.JSONDecodeError,ObligationValidationError)) else 'FAILED'
        # Do not persist arbitrary exception strings (may contain credentials or raw response).
        message = 'Provider timeout' if status=='TIMEOUT' else 'Invalid model response' if status=='FAILED_VALIDATION' else type(exc).__name__
        conn.execute('''UPDATE legal_extraction_attempt SET status=%s,error_type=%s,error_message=%s,finished_at=now() WHERE attempt_id=%s''',(status,type(exc).__name__,message,aid))
        if is_credit_error(exc):
            from .cascade import CreditExhausted
            raise CreditExhausted('Provider billing/quota exhausted') from exc
        return [], {'attempt_id':str(aid),'outcome':status,'uncertain':True,'error':type(exc).__name__,'obligations':0}
