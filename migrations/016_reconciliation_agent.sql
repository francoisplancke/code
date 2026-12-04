CREATE TABLE IF NOT EXISTS legal_reconciliation_attempt (
 attempt_id uuid PRIMARY KEY,
 jurisdiction text NOT NULL CHECK (jurisdiction IN ('EU','FR')),
 source_id text NOT NULL, source_checksum text NOT NULL,
 fingerprint text NOT NULL, agent_version text NOT NULL,
 provider text NOT NULL, model text NOT NULL, model_revision text NOT NULL,
 status text NOT NULL CHECK(status IN ('RUNNING','RECEIVED','SUCCESS','FAILED_VALIDATION','FAILED','TIMEOUT')),
 input jsonb NOT NULL, raw_response text, proposal jsonb, error_type text,
 started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
 CHECK(status <> 'SUCCESS' OR proposal IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS legal_reconciliation_cache ON legal_reconciliation_attempt(fingerprint,status);
CREATE INDEX IF NOT EXISTS legal_reconciliation_source ON legal_reconciliation_attempt(jurisdiction,source_id,source_checksum,started_at);
