BEGIN;

ALTER TABLE legal_extraction_cohort
    ADD COLUMN IF NOT EXISTS bulk_queue boolean NOT NULL DEFAULT false;

CREATE INDEX IF NOT EXISTS legal_extraction_bulk_cohort_idx
    ON legal_extraction_cohort (created_at, cohort_id) WHERE bulk_queue;

COMMIT;
