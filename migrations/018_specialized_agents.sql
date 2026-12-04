CREATE TABLE IF NOT EXISTS legal_agent_operation_attempt (
 attempt_id uuid PRIMARY KEY, fingerprint text NOT NULL,
 jurisdiction text NOT NULL CHECK(jurisdiction IN ('EU','FR')),
 source_id text NOT NULL, source_checksum text NOT NULL,
 operation text NOT NULL, input jsonb NOT NULL,
 status text NOT NULL CHECK(status IN ('RUNNING','RECEIVED','SUCCESS','PARTIAL','FAILED_VALIDATION','DEFERRED_CONTEXT','PROBE_ERROR','HTTP_ERROR','TIMEOUT','FAILED','TRUNCATED')),
 budget jsonb, raw_response text, metadata jsonb, result jsonb,
 started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz
);
CREATE INDEX IF NOT EXISTS legal_agent_operation_cache ON legal_agent_operation_attempt(fingerprint,status);
