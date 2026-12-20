BEGIN;

CREATE TABLE IF NOT EXISTS legal_extraction_cohort (
    cohort_id text PRIMARY KEY,
    seed text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS legal_extraction_cohort_source (
    cohort_id text NOT NULL REFERENCES legal_extraction_cohort(cohort_id),
    jurisdiction text NOT NULL CHECK (jurisdiction IN ('EU', 'FR')),
    source_id text NOT NULL,
    source_checksum text NOT NULL,
    source_text text NOT NULL,
    stratum text NOT NULL,
    benchmark boolean NOT NULL,
    ordinal integer NOT NULL,
    PRIMARY KEY (cohort_id, jurisdiction, source_id),
    UNIQUE (cohort_id, ordinal)
);

CREATE TABLE IF NOT EXISTS legal_extraction_cohort_provider (
    cohort_id text NOT NULL REFERENCES legal_extraction_cohort(cohort_id),
    provider text NOT NULL CHECK (provider IN ('local', 'qwen')),
    configuration jsonb NOT NULL,
    PRIMARY KEY (cohort_id, provider)
);

ALTER TABLE legal_extraction_attempt ADD COLUMN IF NOT EXISTS cohort_id text
    REFERENCES legal_extraction_cohort(cohort_id);
ALTER TABLE legal_extraction_attempt ADD COLUMN IF NOT EXISTS request_metadata jsonb;
ALTER TABLE legal_extraction_attempt ADD COLUMN IF NOT EXISTS response_metadata jsonb;
ALTER TABLE legal_extraction_attempt ADD COLUMN IF NOT EXISTS response_body text;
CREATE UNIQUE INDEX IF NOT EXISTS legal_cohort_attempt_unique
    ON legal_extraction_attempt (cohort_id, jurisdiction, source_id, provider)
    WHERE cohort_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS legal_extraction_revalidation (
    fingerprint text PRIMARY KEY,
    attempt_id uuid NOT NULL REFERENCES legal_extraction_attempt(attempt_id),
    validator_version text NOT NULL,
    result jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS legal_extraction_selection (
    fingerprint text PRIMARY KEY,
    cohort_id text NOT NULL REFERENCES legal_extraction_cohort(cohort_id),
    jurisdiction text NOT NULL,
    source_id text NOT NULL,
    policy_version text NOT NULL,
    result jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (cohort_id, jurisdiction, source_id)
        REFERENCES legal_extraction_cohort_source(cohort_id, jurisdiction, source_id)
);

COMMIT;
