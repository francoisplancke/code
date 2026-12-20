"""Transactional PostgreSQL persistence of derived obligations."""
from __future__ import annotations
import json
import uuid
from .extract import checksum, PIPELINE_VERSION, PROMPT_VERSION, deterministic, llm_extract


def insert_obligation(conn, *, run_id, jurisdiction, source_id, source_checksum, ob,
                      extractor, confidence=None, raw_output=None, review_status='UNREVIEWED'):
    obligation_id = uuid.uuid4()
    conn.execute('''INSERT INTO legal_obligation
      (obligation_id,run_id,jurisdiction,legi_version_id,eu_provision_id,
       source_checksum,source_excerpt,span_start,span_end,actor,modality,
       action,object,conditions,exceptions,deadline,frequency,threshold,
       territorial_scope,temporal_scope,confidence,evidence,raw_output,review_status)
      VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,
              %s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s)''',
      (obligation_id,run_id,jurisdiction,source_id if jurisdiction=='FR' else None,
       source_id if jurisdiction=='EU' else None,source_checksum,ob['source_excerpt'],
       ob['span_start'],ob['span_end'],ob['actor'],ob['modality'],ob['action'],
       ob['object'],json.dumps(ob['conditions']),json.dumps(ob['exceptions']),
       ob['deadline'],ob['frequency'],ob['threshold'],ob['territorial_scope'],
       ob['temporal_scope'],confidence,
       json.dumps([{'source_excerpt':ob['source_excerpt'],'span_start':ob['span_start'],
                    'span_end':ob['span_end'],'extractor':extractor}]),
       json.dumps(raw_output) if raw_output is not None else None, review_status))
    return obligation_id


def extract_and_store(conn, *, jurisdiction: str, source_id: str, source_text: str,
                      mode: str = 'deterministic', chat_fn=None, provider=None, model=None, attempt_id=None,
                      pipeline_version=None):
    """One run per source. Caller owns connection; errors roll back the whole run.

    Do not use this function inside a larger uncommitted transaction.
    """
    if jurisdiction not in ('FR', 'EU') or mode not in ('deterministic', 'llm', 'hybrid'):
        raise ValueError('invalid jurisdiction or extraction mode')
    if not source_text.strip() or not source_id:
        raise ValueError('source_id and source_text required')
    if mode != 'deterministic' and chat_fn is None:
        raise ValueError('LLM mode requires chat_fn')
    run_id = uuid.uuid4()
    kind = {'deterministic':'DETERMINISTIC', 'llm':'LLM', 'hybrid':'HYBRID'}[mode]
    try:
        with conn.transaction():
            # Validate source identity and content against the canonical database.
            if jurisdiction == 'FR':
                row = conn.execute('SELECT contenu FROM version WHERE id = %s', (source_id,)).fetchone()
            else:
                row = conn.execute('SELECT text FROM eu_provision WHERE provision_id = %s', (source_id,)).fetchone()
            if row is None or row[0] != source_text:
                raise ValueError('source not found or content differs from PostgreSQL')
            conn.execute('''INSERT INTO legal_obligation_run
                (run_id,pipeline_version,extractor_kind,provider,model,prompt_version,parameters)
                VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb)''',
                (run_id, pipeline_version or ("r7.6.0-v1" if attempt_id else PIPELINE_VERSION),kind,provider,model,PROMPT_VERSION if mode != 'deterministic' else None,
                 json.dumps({'mode':mode,'source_jurisdiction':jurisdiction,'source_id':source_id})))
            diagnostics = {'candidates': 0, 'rejected': 0, 'rejections': []}
            llm_items = []
            items = deterministic(source_text) if mode in ('deterministic','hybrid') else []
            if mode in ('llm','hybrid'):
                llm_items, _ = llm_extract(source_text, chat_fn, diagnostics=diagnostics)
                items += llm_items
            seen = set()
            count = 0
            for item in items:
                ob = item.obligation
                key = json.dumps(ob, sort_keys=True, ensure_ascii=False)
                if key in seen:
                    continue
                seen.add(key)
                insert_obligation(conn, run_id=run_id, jurisdiction=jurisdiction, source_id=source_id,
                                  source_checksum=checksum(source_text), ob=ob, extractor=item.extractor,
                                  confidence=item.confidence, raw_output=item.raw_output)
                count += 1
            run_status = 'FAILED' if diagnostics['candidates'] > 0 and not llm_items and mode == 'llm' else 'SUCCEEDED'
            outcome = ('FAILED_VALIDATION' if run_status == 'FAILED' else
                       'PARTIAL' if diagnostics['rejected'] else
                       'EMPTY' if count == 0 else 'SUCCESS')
            conn.execute("""UPDATE legal_obligation_run
                SET status=%s, finished_at=now(), parameters=parameters || %s::jsonb
                WHERE run_id=%s""", (run_status, json.dumps({'outcome': outcome, 'validation': diagnostics}), run_id))
            if attempt_id is not None:
                conn.execute("""UPDATE legal_extraction_attempt SET run_id=%s,status=%s,
                    validation=%s::jsonb,candidate_count=%s,finished_at=now() WHERE attempt_id=%s""",
                    (run_id,outcome,json.dumps(diagnostics),count,attempt_id))
        return {'run_id':str(run_id),'obligations':count,'mode':mode,'source_checksum':checksum(source_text),
                'outcome': outcome, 'candidates': diagnostics['candidates'], 'rejected': diagnostics['rejected']}
    except Exception:
        conn.rollback()
        raise
