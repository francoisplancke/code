"""Sequential worker. Durable claims; ambiguous crashes require manual review."""
import os, uuid
from urllib.error import HTTPError
from .reconciliation import snapshot, Ontology, rows
from .specialized import plan, digest, canonical, SPECS
from .constrained import messages, schema, validate, VERSION
from .constrained_runner import run as local_run
from legal.llm.structured_transport import complete, request_spec

def remote_spec(task,cfg):
    msg=messages(task); sch=schema(task)
    msg[0]['content']='Analyse juridique documentaire. '+msg[0]['content']+' Ne recopie pas les consignes dans la justification. Explique les différences concrètes entre les prescriptions.'
    if cfg.provider=='gemini':
        msg[0]['content']+=' Examine uniquement la prescription du candidat. Le présent de l’indicatif peut être normatif. Ne confonds pas une obligation atomique avec la couverture de toute la disposition. Ne transfère pas un délai entre actions sans preuve. Pour les acteurs, distingue les alternatives conditionnelles et rattache chaque acteur à son action.'
    msg[0]['content']+=' Schéma JSON attendu : '+canonical(sch)
    cap=SPECS[task['operation']][2]
    key=digest(['r7.6.3.2-remote-v1',VERSION,task,msg,sch,cfg.provider,cfg.model,cfg.base_url,os.getenv('LEGAL_LLM_'+cfg.provider.upper()+'_REVISION',''),cap])
    return msg,sch,cap,key

def current_task(conn,job):
    ontology=Ontology.load(conn); data=snapshot(conn,job['jurisdiction'],job['source_id'],ontology)
    tasks,_=plan(data)
    task=job['payload']['task']
    return ontology, next((t for t in tasks if canonical(t)==canonical(task)),None)

def process(conn,job,cfg,budget=None,execute=False,allow_paid=False):
    if not conn.autocommit: raise ValueError('autocommit required')
    provider=job['provider']; fp=job['fingerprint']
    if provider!=cfg.provider: raise ValueError('provider mismatch')
    if provider!='local' and execute and (not allow_paid or budget is None): raise ValueError('paid authorization and budget required')
    lock=int.from_bytes(bytes.fromhex(fp[:16]),'big',signed=True)
    conn.execute('SELECT pg_advisory_lock(%s)',(lock,))
    try:
        if conn.execute('SELECT 1 FROM legal_agent_queue_execution WHERE fingerprint=%s',(fp,)).fetchone(): return {'status':'ALREADY_CLAIMED'}
        ontology,task=current_task(conn,job)
        def claim(status,aid=None,n=0,cost=0):
            conn.execute('INSERT INTO legal_agent_queue_execution(fingerprint,provider,status,attempt_id,reserved_tokens,reserved_cost) VALUES (%s,%s,%s,%s,%s,%s)',(fp,provider,status,aid,n,cost))
        def finish(status,result):
            conn.execute('UPDATE legal_agent_queue_execution SET status=%s,attempt_id=%s,details=%s::jsonb,finished_at=now() WHERE fingerprint=%s',(status,result.get('attempt_id'),canonical(result),fp)); return result
        if task is None:
            if execute: claim('STALE')
            return {'status':'STALE'}
        if provider=='local':
            cached=local_run(conn,task,cfg,False,ontology=ontology)
            if not execute: return cached
            claim('RUNNING'); result=cached if cached.get('cache_hit') else local_run(conn,task,cfg,True,ontology=ontology)
            return finish('DONE' if result['status'] in ('SUCCESS','PARTIAL','FAILED_VALIDATION','TRUNCATED') else 'FAILED',result)
        msg,sch,cap,key=remote_spec(task,cfg)
        # Cross-policy deduplication, including uncertain prior calls.
        remote_lock=int.from_bytes(bytes.fromhex(key[:16]),'big',signed=True)
        conn.execute('SELECT pg_advisory_lock(%s)',(remote_lock,))
        try:
            old=conn.execute('SELECT attempt_id,status FROM legal_agent_operation_attempt WHERE fingerprint=%s ORDER BY started_at DESC LIMIT 1',(key,)).fetchone()
            if old:
                result={'attempt_id':str(old[0]),'status':old[1],'cache_hit':True}
                if execute: claim('RUNNING'); finish('DONE' if old[1] in ('SUCCESS','PARTIAL','FAILED_VALIDATION','TRUNCATED') else 'FAILED',result)
                return result
            _,_,payload=request_spec(cfg,msg,cap,sch)
            estimate=len(canonical(payload).encode('utf-8'))+512
            if not execute: return {'status':'WOULD_RUN','estimated_input_tokens':estimate,'output_cap':cap}
            reserved=budget.reserve(estimate,cap)
            if reserved is None: return {'status':'BUDGET_EXHAUSTED'}
            aid=uuid.uuid4(); n,cost=reserved
            stored={**task,'lot3':True,'provider':provider,'model':cfg.model,'remote_version':'r7.6.3.2-remote-v1'}
            with conn.transaction():
                conn.execute("INSERT INTO legal_agent_operation_attempt(attempt_id,fingerprint,jurisdiction,source_id,source_checksum,operation,input,status,budget) VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb,'RUNNING',%s::jsonb)",(aid,key,task['jurisdiction'],task['source_id'],task['source_checksum'],task['operation'],canonical(stored),canonical({'estimated_input_tokens':estimate,'output_tokens':cap,'reserved_cost':str(cost)})))
                claim('RUNNING',aid,n,cost)
            meta={}; result=None
            try:
                raw,meta=complete(cfg,msg,cap,sch)
            except HTTPError as e:
                status='HTTP_ERROR'; meta={'http_status':e.code}
            except Exception as e:
                status='FAILED'; meta={'error_type':type(e).__name__}
            else:
                conn.execute("UPDATE legal_agent_operation_attempt SET status='RECEIVED',raw_response=%s,metadata=%s::jsonb WHERE attempt_id=%s",(raw,canonical(meta),aid))
                try:
                    result=validate(raw,task,ontology); status='TRUNCATED' if meta.get('finish_reason') in ('length','MAX_TOKENS') else result['status']
                except Exception as e:
                    status='FAILED_VALIDATION'; meta['validation_error']=type(e).__name__
            conn.execute('UPDATE legal_agent_operation_attempt SET status=%s,metadata=%s::jsonb,result=%s::jsonb,finished_at=now() WHERE attempt_id=%s',(status,canonical(meta),canonical(result),aid))
            return finish('DONE' if status in ('SUCCESS','PARTIAL','FAILED_VALIDATION','TRUNCATED') else 'FAILED',{'status':status,'attempt_id':str(aid),'cache_hit':False,'metadata':meta})
        finally: conn.execute('SELECT pg_advisory_unlock(%s)',(remote_lock,))
    finally: conn.execute('SELECT pg_advisory_unlock(%s)',(lock,))
