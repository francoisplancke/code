BEGIN;

CREATE OR REPLACE VIEW legal_cohort_obligation AS
    SELECT a.cohort_id, o.obligation_id
    FROM legal_extraction_attempt a
    JOIN legal_obligation o USING (run_id)
    WHERE a.cohort_id IS NOT NULL
    UNION
    SELECT a.cohort_id, p.obligation_id
    FROM legal_extraction_recovered_publication p
    JOIN legal_extraction_revalidation v ON v.fingerprint = p.validation_fingerprint
    JOIN legal_extraction_attempt a USING (attempt_id)
    WHERE a.cohort_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS legal_cohort_import (
    origin text NOT NULL,
    cohort_id text NOT NULL,
    fingerprint text NOT NULL,
    obligation_count integer NOT NULL CHECK (obligation_count >= 0),
    imported_at timestamptz NOT NULL DEFAULT now(),
    indexed_at timestamptz,
    PRIMARY KEY (origin, cohort_id, fingerprint)
);

COMMIT;
