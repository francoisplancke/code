-- R7.6.0: additive journal; historical runs remain untouched.
CREATE TABLE IF NOT EXISTS legal_extraction_attempt (
 attempt_id uuid PRIMARY KEY,
 jurisdiction text NOT NULL CHECK (jurisdiction IN ('EU','FR')),
 source_id text NOT NULL,
 source_checksum text NOT NULL,
 provider text NOT NULL,
 model text,
 pipeline_version text NOT NULL,
 prompt_version text NOT NULL,
 prompt_checksum text NOT NULL,
 retry_of uuid REFERENCES legal_extraction_attempt(attempt_id),
 run_id uuid UNIQUE REFERENCES legal_obligation_run(run_id),
 status text NOT NULL CHECK (status IN ('RUNNING','RECEIVED','SUCCESS','EMPTY','PARTIAL','FAILED_VALIDATION','TIMEOUT','FAILED')),
 raw_response text,
 validation jsonb,
 candidate_count integer CHECK (candidate_count >= 0),
 error_type text,
 error_message text,
 started_at timestamptz NOT NULL DEFAULT now(),
 finished_at timestamptz
);
CREATE INDEX IF NOT EXISTS legal_extraction_attempt_source_idx ON legal_extraction_attempt(jurisdiction,source_id,source_checksum,provider,started_at);
CREATE INDEX IF NOT EXISTS legal_extraction_attempt_status_idx ON legal_extraction_attempt(status);
