BEGIN;
CREATE TABLE IF NOT EXISTS legal_agent_observation_comparison (
 fingerprint text PRIMARY KEY, jurisdiction text NOT NULL CHECK(jurisdiction IN ('EU','FR')),
 source_id text NOT NULL, source_checksum text NOT NULL, comparison_version text NOT NULL,
 result jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS legal_agent_comparison_source ON legal_agent_observation_comparison(jurisdiction,source_id,source_checksum);
CREATE TABLE IF NOT EXISTS legal_agent_usage_snapshot (
 attempt_id uuid NOT NULL REFERENCES legal_agent_operation_attempt(attempt_id),
 accounting_version text NOT NULL, fingerprint text NOT NULL, usage jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(attempt_id,accounting_version,fingerprint)
);
COMMIT;
