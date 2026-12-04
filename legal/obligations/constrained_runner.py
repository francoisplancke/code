import os, uuid
from urllib.error import HTTPError, URLError
from .specialized import SPECS, digest, canonical
from .constrained import VERSION, messages, schema, validate
from legal.llm.context_budget import probe
from legal.llm.local_structured import complete

def run(conn,task,cfg,execute=False,margin=512,ontology=None,correction=None):
    task={**task,"lot3":True,"correction":correction}
    if ontology and ontology.version!=task["ontology_version"]: raise ValueError("ontology changed")
    if not conn.autocommit: raise ValueError('autocommit required')
    msg=messages(task,correction); cap=SPECS[task['operation']][2]
    key=digest([VERSION,task,msg,schema(task),cfg.model,cfg.base_url,os.getenv('LEGAL_LLM_LOCAL_REVISION',''),cap,margin]); lock=int.from_bytes(bytes.fromhex(key[:16]),'big',signed=True)
    conn.execute('SELECT pg_advisory_lock(%s)',(lock,))
    try:
        cached=conn.execute("SELECT attempt_id,status FROM legal_agent_operation_attempt WHERE fingerprint=%s AND status IN ('SUCCESS','PARTIAL','FAILED_VALIDATION','TRUNCATED') ORDER BY (status='SUCCESS') DESC,started_at DESC LIMIT 1",(key,)).fetchone()
        if cached: return {'status':cached[1],'cache_hit':True,'attempt_id':str(cached[0])}
        if not execute: return {'status':'WOULD_RUN','cache_hit':False,'fingerprint':key}
        aid=uuid.uuid4(); conn.execute("INSERT INTO legal_agent_operation_attempt(attempt_id,fingerprint,jurisdiction,source_id,source_checksum,operation,input,status) VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb,'RUNNING')",(aid,key,task['jurisdiction'],task['source_id'],task['source_checksum'],task['operation'],canonical(task)))
        budget=None; meta={}; result=None
        try:
            budget=probe(cfg,msg); budget.update(output_tokens=cap,margin=margin)
            status='DEFERRED_CONTEXT' if budget['input_tokens']+cap+margin>budget['context'] else 'RUNNING'
        except Exception as e:
            status='PROBE_ERROR'; meta={'error_type':type(e).__name__}
        if status=='RUNNING':
            conn.execute('UPDATE legal_agent_operation_attempt SET budget=%s::jsonb WHERE attempt_id=%s',(canonical(budget),aid))
            try:
                raw,meta=complete(cfg,msg,cap,schema(task))
            except HTTPError as e:
                status='HTTP_ERROR'; meta={'http_status':e.code,'body':e.read(4096).decode('utf-8','replace')}
            except (TimeoutError,URLError) as e:
                status='TIMEOUT' if isinstance(e,TimeoutError) or isinstance(getattr(e,'reason',None),TimeoutError) else 'FAILED'; meta={'error_type':type(e).__name__}
            except Exception as e:
                status='FAILED'; meta={'error_type':type(e).__name__}
            else:
                conn.execute("UPDATE legal_agent_operation_attempt SET status='RECEIVED',raw_response=%s,metadata=%s::jsonb WHERE attempt_id=%s",(raw,canonical(meta),aid))
                result=validate(raw,task,ontology); status='TRUNCATED' if meta.get('finish_reason')=='length' else result['status']
        conn.execute('UPDATE legal_agent_operation_attempt SET status=%s,budget=%s::jsonb,metadata=%s::jsonb,result=%s::jsonb,finished_at=now() WHERE attempt_id=%s',(status,canonical(budget),canonical(meta),canonical(result),aid))
        return {'status':status,'attempt_id':str(aid),'cache_hit':False,'budget':budget}
    finally: conn.execute('SELECT pg_advisory_unlock(%s)',(lock,))
