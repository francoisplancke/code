from .assertion_schema import FIELDS
from .assertion_provenance import assertion


def extract_candidate(c, text):
    proof = [dict(start=c.get('span_start'), end=c.get('span_end'), text=c.get('source_excerpt'))]
    provenance = {k:c.get(k) for k in ('provider','model','pipeline_version','prompt_version','extractor_kind')}
    provenance.update(origin='legal_obligation', run_id=str(c['run_id']),
                      extraction_attempt_id=str(c['extraction_attempt_id']) if c.get('extraction_attempt_id') else None,
                      evidence_scope='CANDIDATE_EXCERPT')
    for field, dimension in FIELDS.items():
        value = c.get(field)
        if value is None or value == '' or value == []: continue
        # Preserve list grouping: no implicit AND/OR or flattening of exceptions.
        yield assertion(c,c['obligation_id'],dimension,value,'EXTRACTED',proof,
                        dict(provenance,field=field),text)
