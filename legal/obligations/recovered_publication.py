"""Human selection and transactional publication of recovered extractions."""
from uuid import uuid4

from .extract import checksum
from .extraction_benchmark import CORPORA
from .reconciliation import canonical, rows
from .schema import validate_obligation
from .storage import insert_obligation

ELIGIBLE = """
    SELECT v.fingerprint, v.result, a.attempt_id, a.jurisdiction, a.source_id,
           a.source_checksum, a.provider, a.model, a.prompt_version, s.source_text
    FROM legal_extraction_revalidation v
    JOIN legal_extraction_attempt a USING (attempt_id)
    JOIN legal_extraction_cohort_source s ON (s.cohort_id,s.jurisdiction,s.source_id,s.source_checksum)
        = (a.cohort_id,a.jurisdiction,a.source_id,a.source_checksum)
    WHERE a.cohort_id=%s AND a.provider='local' AND a.status='FAILED_VALIDATION'
      AND v.validator_version='r766-validator-v2' AND v.result->>'error' IS NULL
      AND jsonb_array_length(v.result->'diagnostics'->'normalizations') > 0
"""


def candidate_normalizations(version):
    diagnostics = version['result']['diagnostics']
    rejected = {entry['index'] for entry in diagnostics['rejections']}
    originals = [i for i in range(diagnostics['candidates']) if i not in rejected]
    return [[entry for entry in diagnostics['normalizations'] if entry['index'] == i]
            for i in originals]


def review_sheet(conn, cohort):
    candidates = []
    sources = {}
    for version in rows(conn, ELIGIBLE + ' ORDER BY a.jurisdiction, a.source_id, v.fingerprint', (cohort,)):
        publications = rows(conn, """
            SELECT candidate_index, obligation_id FROM legal_extraction_recovered_publication
            WHERE validation_fingerprint=%s
        """, (version['fingerprint'],))
        published = {p['candidate_index']: str(p['obligation_id']) for p in publications}
        # Diagnostics use the original JSON indices, candidates use compact indices.
        for index, (value, normalizations) in enumerate(zip(
            version['result']['candidates'], candidate_normalizations(version), strict=True,
        )):
            if index not in published and normalizations:
                source_ref = f"{version['jurisdiction']}/{version['source_id']}"
                sources[source_ref] = version['source_text']
                candidates.append(dict(validation=version['fingerprint'], index=index, approved=False,
                                       note='', source=source_ref, value=value,
                                       normalizations=normalizations))
    return dict(cohort=cohort, reviewer='', sources=sources, candidates=candidates)


def approvals(sheet):
    if not isinstance(sheet['candidates'], list):
        raise ValueError('candidates: liste requise')
    approved = {}
    for entry in sheet['candidates']:
        flag = entry['approved']
        if type(flag) is not bool:
            raise ValueError('approved doit être un booléen')
        if not flag:
            continue
        index = entry['index']
        fingerprint = entry['validation']
        note = entry['note'].strip()
        if type(index) is not int or index < 0 or not note or not isinstance(fingerprint, str):
            raise ValueError('Approbation invalide: validation, index et note requis')
        key = (fingerprint, index)
        if key in approved:
            raise ValueError(f'Approbation dupliquée: {key}')
        approved[key] = note
    if not approved or not sheet['reviewer'].strip():
        raise ValueError('Un relecteur et au moins un candidat approuvé sont requis')
    return approved


def recovered_candidate(version, index):
    normalizations = candidate_normalizations(version)
    if index >= len(normalizations) or not normalizations[index]:
        raise ValueError(f'Ce candidat ne correspond pas à une conversion: {index}')
    return version['result']['candidates'][index]


def publish(conn, sheet, execute, *, exploratory=False):
    reviewed = {} if exploratory else approvals(sheet)
    reviewer = None if exploratory else sheet['reviewer'].strip()
    mode = 'EXPLORATORY' if exploratory else 'MANUAL'
    result = []
    with conn.transaction():
        if execute:
            # Serialize catalogue reconciliation across separate approval files.
            conn.execute('SELECT pg_advisory_xact_lock(766028)')
        else:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        versions = {v['fingerprint']: v for v in rows(conn, ELIGIBLE, (sheet['cohort'],))}
        if exploratory:
            if not conn.execute('SELECT 1 FROM legal_extraction_cohort WHERE cohort_id=%s',
                                (sheet['cohort'],)).fetchone():
                raise ValueError('Cohorte inconnue')
            reviewed = {
                (fingerprint, index): None
                for fingerprint, version in versions.items()
                for index, normalizations in enumerate(candidate_normalizations(version))
                if normalizations
            }
        for (fingerprint, index), note in sorted(reviewed.items()):
            if fingerprint not in versions:
                raise ValueError(f'Validation non éligible: {fingerprint}')
            version = versions[fingerprint]
            jurisdiction, ident = version['jurisdiction'], version['source_id']
            table, column, content = CORPORA[jurisdiction]
            row = conn.execute(f'SELECT {content} FROM {table} WHERE {column}=%s'
                               + (' FOR SHARE' if execute else ''), (ident,)).fetchone()
            if not row or checksum(row[0]) != version['source_checksum']:
                if exploratory:
                    result.append(dict(validation=fingerprint, index=index,
                                       status='STALE_SOURCE', obligation_id=None))
                    continue
                raise ValueError(f'Source modifiée ou indisponible: {jurisdiction}/{ident}')
            candidate = validate_obligation(recovered_candidate(version, index), source_text=row[0])
            linked = conn.execute("""
                SELECT obligation_id FROM legal_extraction_recovered_publication
                WHERE validation_fingerprint=%s AND candidate_index=%s
            """, (fingerprint, index)).fetchone()
            if linked:
                result.append(dict(validation=fingerprint, index=index,
                                   status='ALREADY_PUBLISHED', obligation_id=str(linked[0])))
                continue
            source_fk = 'eu_provision_id' if jurisdiction == 'EU' else 'legi_version_id'
            duplicate = conn.execute(f"""
                SELECT o.obligation_id FROM legal_obligation o
                WHERE o.jurisdiction=%s AND o.{source_fk}=%s AND o.source_checksum=%s
                  AND NOT EXISTS (
                    SELECT 1 FROM jsonb_each(%s::jsonb) AS field(key, value)
                    WHERE to_jsonb(o)->field.key IS DISTINCT FROM field.value
                  )
                ORDER BY o.created_at, o.obligation_id LIMIT 1
            """, (jurisdiction, ident, version['source_checksum'], canonical(candidate))).fetchone()
            status = 'REUSES_EXISTING' if duplicate else 'INSERTED' if execute else 'WOULD_INSERT'
            obligation_id = duplicate[0] if duplicate else None
            if execute:
                if obligation_id is None:
                    run_id = uuid4()
                    provenance = dict(cohort=sheet['cohort'], validation=fingerprint, candidate_index=index,
                                      attempt_id=str(version['attempt_id']), publication_mode=mode)
                    conn.execute("""
                        INSERT INTO legal_obligation_run
                        (run_id,pipeline_version,extractor_kind,provider,model,prompt_version,parameters,status,finished_at)
                        VALUES (%s,'r7.6.6-recovered-v1','LLM',%s,%s,%s,%s::jsonb,'SUCCEEDED',now())
                    """, (run_id, version['provider'], version['model'], version['prompt_version'], canonical(provenance)))
                    obligation_id = insert_obligation(
                        conn, run_id=run_id, jurisdiction=jurisdiction, source_id=ident,
                        source_checksum=version['source_checksum'], ob=candidate, extractor='LLM',
                        raw_output=provenance, review_status='NEEDS_REVIEW',
                    )
                conn.execute("""
                    INSERT INTO legal_extraction_recovered_publication
                    (validation_fingerprint,candidate_index,obligation_id,reviewer,review_note,
                     reused_existing,publication_mode)
                    VALUES (%s,%s,%s,%s,%s,%s,%s)
                """, (fingerprint, index, obligation_id, reviewer, note, bool(duplicate), mode))
            result.append(dict(validation=fingerprint, index=index, status=status,
                               obligation_id=str(obligation_id) if obligation_id else None))
    return dict(execute=execute, results=result, llm_calls=0)
