"""Versioned extraction cohort, model observations and offline selection."""
from collections import Counter
import json
import os
from time import monotonic
from urllib.error import URLError
from uuid import uuid4

from legal.llm.benchmark_transport import parse_body, request_body, send
from .extract import PROMPT_VERSION, SYSTEM_PROMPT, checksum, llm_extract
from .reconciliation import canonical, rows
from .schema import ObligationValidationError
from .specialized import digest
from .storage import extract_and_store

VALIDATOR = 'r766-validator-v2'
POLICY_VERSION = 'r766-selection-v1'
POLICIES = ('local', 'qwen', 'union')
CORPORA = {
    'EU': ('eu_provision', 'provision_id', 'text'),
    'FR': ('version', 'id', 'contenu'),
}


def source_text(conn, jurisdiction, source_id):
    table, ident, content = CORPORA[jurisdiction]
    row = conn.execute(f'SELECT {content} FROM {table} WHERE {ident}=%s', (source_id,)).fetchone()
    return row[0] if row else None


def sample(conn, jurisdiction, seed, limit):
    if jurisdiction == 'EU':
        corpus = """
            SELECT p.provision_id AS source_id, p.text AS source_text,
                   coalesce(nullif(a.act_type,''), 'OTHER') AS family
            FROM eu_provision p JOIN eu_act a USING (celex)
            WHERE upper(p.kind) IN ('ARTICLE', 'PARAGRAPH', 'ALINEA', 'POINT')
        """
    else:
        corpus = """
            SELECT v.id::text AS source_id, v.contenu AS source_text,
                   coalesce(nullif(t.type,''), 'OTHER') AS family
            FROM version v JOIN unite u ON u.id=v.unite_id
            LEFT JOIN texte t ON t.id=u.texte_id
            WHERE v.etat='VIGUEUR'
        """
    return rows(conn, f"""
        WITH corpus AS ({corpus}),
        eligible AS (
            SELECT DISTINCT ON (md5(source_text)) source_id, source_text,
                   family || ':' || CASE WHEN length(source_text)<500 THEN 'short'
                     WHEN length(source_text)<2000 THEN 'medium' ELSE 'long' END AS stratum
            FROM corpus WHERE length(btrim(source_text)) >= 80 AND length(source_text) <= 12000
            ORDER BY md5(source_text), source_id
        ), ranked AS (
            SELECT *, row_number() OVER (PARTITION BY stratum ORDER BY md5(%s || ':' || source_id), source_id) AS rank
            FROM eligible
        )
        SELECT source_id, source_text, stratum FROM ranked
        ORDER BY rank, md5(%s || ':' || stratum), stratum, source_id LIMIT %s
    """, (seed, seed, limit))


def prepare(conn, cohort, seed, per_side, benchmark_per_side, pins):
    """Freeze a seeded cohort. Explicit pins carry domain / pair labels."""
    if any(pin['jurisdiction'] not in CORPORA for pin in pins):
        raise ValueError('Juridiction inconnue dans les sources imposées')
    with conn.transaction():
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
        conn.execute('INSERT INTO legal_extraction_cohort (cohort_id,seed) VALUES (%s,%s)', (cohort, seed))
        ordinal = 0
        for jurisdiction in CORPORA:
            selected = []
            seen = set()
            for pin in pins:
                if pin['jurisdiction'] != jurisdiction:
                    continue
                ident = pin['source_id']
                text = source_text(conn, jurisdiction, ident)
                if ident in seen or not isinstance(text, str) or not text.strip() or len(text) > 12000:
                    raise ValueError(f'Source imposée dupliquée ou inéligible: {jurisdiction}/{ident}')
                selected.append(dict(source_id=ident, source_text=text, stratum=pin.get('stratum') or 'pinned'))
                seen.add(ident)
            if len(selected) > per_side:
                raise ValueError(f'Trop de sources imposées pour {jurisdiction}')
            for item in sample(conn, jurisdiction, seed, per_side + len(seen)):
                if len(selected) == per_side:
                    break
                if item['source_id'] not in seen:
                    selected.append(item)
            if len(selected) != per_side:
                raise ValueError(f'Effectif insuffisant pour {jurisdiction}: {len(selected)}/{per_side}')
            for index, item in enumerate(selected):
                ordinal += 1
                conn.execute("""
                    INSERT INTO legal_extraction_cohort_source
                    (cohort_id,jurisdiction,source_id,source_checksum,source_text,stratum,benchmark,ordinal)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                """, (cohort, jurisdiction, item['source_id'], checksum(item['source_text']),
                      item['source_text'], item['stratum'], index < benchmark_per_side, ordinal))
    return {'cohort_id': cohort, 'sources': ordinal, 'benchmark_sources': 2 * benchmark_per_side}


def planned(conn, cohort, provider, limit, benchmark_only):
    return rows(conn, """
        SELECT s.* FROM legal_extraction_cohort_source s
        WHERE s.cohort_id=%s AND (s.benchmark OR NOT %s)
        AND NOT EXISTS (
            SELECT 1 FROM legal_extraction_attempt a
            WHERE (a.cohort_id,a.jurisdiction,a.source_id,a.provider)
                = (s.cohort_id,s.jurisdiction,s.source_id,%s)
        )
        ORDER BY s.ordinal LIMIT %s
    """, (cohort, benchmark_only, provider, limit))


def execute_item(conn, item, config, cap):
    if not conn.autocommit:
        raise ValueError('La campagne exige une connexion autocommit')
    jurisdiction, ident, text = (item[key] for key in ('jurisdiction', 'source_id', 'source_text'))
    messages = [{'role': 'system', 'content': SYSTEM_PROMPT},
                {'role': 'user', 'content': 'Texte source:\n' + text}]
    payload = request_body(config, messages, cap)
    metadata = {'endpoint': config.base_url, 'payload': payload,
                'declared_revision': os.getenv(f'LEGAL_LLM_{config.provider.upper()}_REVISION')}
    aid = uuid4()
    claim = conn.execute("""
        INSERT INTO legal_extraction_attempt
        (attempt_id,cohort_id,jurisdiction,source_id,source_checksum,provider,model,
         pipeline_version,prompt_version,prompt_checksum,status,request_metadata)
        VALUES (%s,%s,%s,%s,%s,%s,%s,'r7.6.6-v1',%s,%s,'RUNNING',%s::jsonb)
        ON CONFLICT DO NOTHING
    """, (aid, item['cohort_id'], jurisdiction, ident, item['source_checksum'],
          config.provider, config.model, PROMPT_VERSION, checksum(SYSTEM_PROMPT), canonical(metadata)))
    if not claim.rowcount:
        return {'source_id': ident, 'jurisdiction': jurisdiction, 'outcome': 'ALREADY_CLAIMED'}

    def finish(status, error):
        conn.execute("""
            UPDATE legal_extraction_attempt SET status=%s,error_type=%s,finished_at=now()
            WHERE attempt_id=%s
        """, (status, error, aid))
        return dict(attempt_id=str(aid), source_id=ident, jurisdiction=jurisdiction,
                    outcome=status, error=error)

    if source_text(conn, jurisdiction, ident) != text:
        return dict(finish('FAILED', 'STALE_SOURCE'), outcome='STALE_SOURCE')

    started = monotonic()
    try:
        code, body = send(config, payload)
    except (OSError, URLError) as error:
        elapsed = round((monotonic() - started) * 1000)
        conn.execute('UPDATE legal_extraction_attempt SET response_metadata=%s::jsonb WHERE attempt_id=%s',
                     (canonical({'latency_ms': elapsed}), aid))
        return finish('TIMEOUT' if isinstance(error, TimeoutError) else 'FAILED', type(error).__name__)
    response_metadata = {'http_status': code, 'latency_ms': round((monotonic() - started) * 1000)}
    conn.execute("""
        UPDATE legal_extraction_attempt SET response_body=%s,status='RECEIVED',
            response_metadata=%s::jsonb WHERE attempt_id=%s
    """, (body, canonical(response_metadata), aid))
    if code != 200:
        return finish('FAILED', f'HTTP_{code}')
    try:
        raw, response_details = parse_body(body)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        return finish('FAILED_VALIDATION', 'INVALID_ENVELOPE')
    response_metadata.update(response_details)
    conn.execute("""
        UPDATE legal_extraction_attempt SET raw_response=%s,response_metadata=%s::jsonb
        WHERE attempt_id=%s
    """, (raw, canonical(response_metadata), aid))
    if raw is None or response_metadata['finish_reason'] in ('length', 'max_tokens'):
        return finish('FAILED_VALIDATION', 'MISSING_CONTENT' if raw is None else 'TRUNCATED')
    try:
        result = extract_and_store(conn, jurisdiction=jurisdiction, source_id=ident, source_text=text,
                                   mode='llm', provider=config.provider, model=config.model,
                                   chat_fn=lambda *args, **kwargs: raw, attempt_id=aid,
                                   pipeline_version='r7.6.6-v1')
    except (ValueError, ObligationValidationError) as error:
        return finish('FAILED_VALIDATION', type(error).__name__)
    return dict(result, attempt_id=str(aid), source_id=ident, jurisdiction=jurisdiction)


def validate_attempt(attempt):
    raw = attempt['raw_response']
    meta = attempt['response_metadata'] or {}
    if raw is None and attempt['response_body'] and meta.get('http_status') == 200:
        try:
            raw, recovered = parse_body(attempt['response_body'])
            meta = {**meta, **recovered}
        except (ValueError, KeyError, TypeError, IndexError, AttributeError):
            pass
    diagnostics = {}
    candidates = []
    error = None
    if raw is not None:
        try:
            extracted, _ = llm_extract(attempt['source_text'], lambda *args, **kwargs: raw,
                                       diagnostics=diagnostics, normalize_null_lists=True)
            candidates = [item.obligation for item in extracted]
        except (ValueError, ObligationValidationError) as exc:
            error = type(exc).__name__
    if meta.get('finish_reason') in ('length', 'max_tokens'):
        error = 'TRUNCATED'
    if raw is None:
        error = attempt['error_type'] or 'NO_RESPONSE'
    result = dict(attempt_id=str(attempt['attempt_id']), provider=attempt['provider'],
                  source_checksum=attempt['source_checksum'], recorded_status=attempt['status'],
                  validator_version=VALIDATOR, raw_checksum=checksum(raw) if raw is not None else None,
                  diagnostics=diagnostics, candidates=candidates, error=error)
    return dict(result, fingerprint=digest(result))


def select(policy, validations):
    retained = set()
    decisions = []
    for version in sorted(validations, key=lambda v: (v['provider'] != 'local', v['fingerprint'])):
        for index, value in enumerate(version['candidates']):
            key = canonical(value)
            if version['error']:
                reason = 'INVALID_RESPONSE'
            elif policy != 'union' and version['provider'] != policy:
                reason = 'PROVIDER_EXCLUDED'
            elif key in retained:
                reason = 'EXACT_DUPLICATE'
            else:
                reason = 'RETAINED'
                retained.add(key)
            decisions.append(dict(validation=version['fingerprint'], attempt_id=version['attempt_id'],
                                  provider=version['provider'], candidate_index=index, reason=reason,
                                  value=value))
    return decisions


ATTEMPTS = """
    SELECT a.*, s.source_text, s.benchmark, s.stratum
    FROM legal_extraction_attempt a JOIN legal_extraction_cohort_source s
      USING (cohort_id,jurisdiction,source_id,source_checksum)
    WHERE a.cohort_id=%s ORDER BY s.ordinal,a.provider
"""


def replay(conn, cohort, policy, execute):
    validations = {}
    counts = Counter()
    fingerprints = []
    for attempt in rows(conn, ATTEMPTS, (cohort,)):
        version = validate_attempt(attempt)
        scope = (attempt['jurisdiction'], attempt['source_id'])
        validations.setdefault(scope, []).append(version)
        if execute:
            conn.execute("""
                INSERT INTO legal_extraction_revalidation
                (fingerprint,attempt_id,validator_version,result) VALUES (%s,%s,%s,%s::jsonb)
                ON CONFLICT DO NOTHING
            """, (version['fingerprint'], attempt['attempt_id'], VALIDATOR, canonical(version)))
    for (jurisdiction, source_id), versions in validations.items():
        decisions = select(policy, versions)
        result = dict(cohort=cohort, jurisdiction=jurisdiction, source_id=source_id,
                      policy=policy, policy_version=POLICY_VERSION,
                      validations=[v['fingerprint'] for v in versions], decisions=decisions)
        fingerprint = digest(result)
        fingerprints.append(fingerprint)
        counts.update(decision['reason'] for decision in decisions)
        if execute:
            conn.execute("""
                INSERT INTO legal_extraction_selection
                (fingerprint,cohort_id,jurisdiction,source_id,policy_version,result)
                VALUES (%s,%s,%s,%s,%s,%s::jsonb) ON CONFLICT DO NOTHING
            """, (fingerprint, cohort, jurisdiction, source_id, POLICY_VERSION, canonical(result)))
    return dict(policy=policy, sources=len(validations), decision_counts=dict(counts),
                fingerprints=fingerprints, llm_calls=0)


def bind_configuration(conn, cohort, config, cap):
    declared = dict(model=config.model, endpoint=config.base_url, max_tokens=cap,
                    prompt_checksum=checksum(SYSTEM_PROMPT),
                    revision=os.getenv(f'LEGAL_LLM_{config.provider.upper()}_REVISION'))
    conn.execute("""
        INSERT INTO legal_extraction_cohort_provider (cohort_id,provider,configuration)
        VALUES (%s,%s,%s::jsonb) ON CONFLICT DO NOTHING
    """, (cohort, config.provider, canonical(declared)))
    saved = conn.execute("""
        SELECT configuration FROM legal_extraction_cohort_provider
        WHERE cohort_id=%s AND provider=%s
    """, (cohort, config.provider)).fetchone()[0]
    if saved != declared:
        raise ValueError('Configuration différente dans cette cohorte. Utiliser une nouvelle cohorte.')


def benchmark(conn, cohort):
    """Produce anonymous outputs and a separate key for paired human review."""
    attempts = [a for a in rows(conn, ATTEMPTS, (cohort,)) if a['benchmark']]
    outputs = {}
    key = {}
    scope = {}
    for attempt in attempts:
        validated = validate_attempt(attempt)
        source = (attempt['jurisdiction'], attempt['source_id'])
        scope.setdefault(source, set()).add(attempt['provider'])
        fingerprint = digest([cohort, validated['fingerprint'], 'blind'])
        data = outputs.setdefault(source, dict(jurisdiction=source[0], source_id=source[1],
                                               source_text=attempt['source_text'],
                                               stratum=attempt['stratum'], answers=[]))
        data['answers'].append(dict(answer_id=fingerprint, candidates=validated['candidates']
                                    if not validated['error'] else []))
        meta = attempt['response_metadata'] or {}
        request = (attempt['request_metadata'] or {}).get('payload') or {}
        key[fingerprint] = dict(provider=attempt['provider'], attempt_id=str(attempt['attempt_id']),
                               status=attempt['status'], validation_error=validated['error'],
                               model=meta.get('model') or attempt['model'],
                               usage=meta.get('usage'), latency_ms=meta.get('latency_ms'),
                               max_tokens=request.get('max_tokens'))
    paired = []
    for source, output in outputs.items():
        if scope[source] == {'local', 'qwen'}:
            output['answers'].sort(key=lambda answer: answer['answer_id'])
            paired.append(output)
    ids = {a['answer_id'] for entry in paired for a in entry['answers']}
    return dict(pairs=paired, key={id_: key[id_] for id_ in sorted(ids)},
                unpaired_sources=len(outputs) - len(paired))


def score(data, judgments):
    """Aggregate reviewed TP, FP, FN and review time, with paired coverage."""
    answers = data['key']
    metrics = {}
    completed = 0
    observed = {}
    fields = ('tp', 'fp', 'fn', 'deadline_correct', 'deadline_total', 'review_seconds')
    if set(judgments) - answers.keys():
        raise ValueError('Identifiants inconnus dans la revue')
    for pair in data['pairs']:
        ids = [answer['answer_id'] for answer in pair['answers']]
        if not all(id_ in judgments for id_ in ids):
            continue
        completed += 1
        for id_ in ids:
            review = judgments[id_]
            if (any(type(review.get(field)) is not int or review[field] < 0 for field in fields)
                    or review['deadline_correct'] > review['deadline_total']):
                raise ValueError(f'Compteurs de revue invalides: {id_}')
            observation = answers[id_]
            provider = observation['provider']
            metrics.setdefault(provider, Counter()).update({field: review[field] for field in fields})
            observed.setdefault(provider, []).append(observation)
    for totals in metrics.values():
        for label, top, bottom in (
            ('precision', 'tp', totals['tp'] + totals['fp']),
            ('recall', 'tp', totals['tp'] + totals['fn']),
            ('deadline_accuracy', 'deadline_correct', totals['deadline_total']),
        ):
            totals[label] = totals[top] / bottom if bottom else None
    operational = {}
    for provider, observations in observed.items():
        usage = [item['usage'] or {} for item in observations]
        counters = {}
        for field in ('prompt_tokens', 'completion_tokens', 'cost'):
            measured = [item[field] for item in usage if type(item.get(field)) in (int, float)]
            counters[field] = dict(sum=sum(measured) if measured else None, reported=len(measured))
        latency = [item['latency_ms'] for item in observations if item['latency_ms'] is not None]
        operational[provider] = dict(usage=counters, mean_latency_ms=sum(latency) / len(latency) if latency else None,
                                     statuses=dict(Counter(item['status'] for item in observations)),
                                     models=sorted({item['model'] for item in observations if item['model']}))
    return dict(reviewed_pairs=completed, total_pairs=len(data['pairs']),
                providers=metrics, operational=operational)
