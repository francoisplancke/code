BEGIN;
CREATE TABLE IF NOT EXISTS legal_agent_semantic_diagnostic (
 attempt_id uuid NOT NULL REFERENCES legal_agent_operation_attempt(attempt_id),
 diagnostic_version text NOT NULL, fingerprint text NOT NULL, risks jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(attempt_id,diagnostic_version,fingerprint)
);
CREATE TABLE IF NOT EXISTS legal_agent_queue (
 fingerprint text PRIMARY KEY, jurisdiction text NOT NULL CHECK(jurisdiction IN ('EU','FR')),
 source_id text NOT NULL, source_checksum text NOT NULL,
 operation text NOT NULL, provider text NOT NULL CHECK(provider IN ('local','deepseek','gemini')),
 motive text NOT NULL CHECK(motive IN ('FALLBACK','QUALITY_AUDIT','COMPLEMENT')),
 policy text NOT NULL, policy_version text NOT NULL, priority integer NOT NULL CHECK(priority BETWEEN 0 AND 100),
 status text NOT NULL DEFAULT 'PLANNED' CHECK(status IN ('PLANNED','CANCELLED')),
 payload jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS legal_agent_queue_source ON legal_agent_queue(jurisdiction,source_id,source_checksum,status,priority DESC);
COMMIT;
