CREATE TABLE IF NOT EXISTS legal_agent_revalidation (
 attempt_id uuid NOT NULL REFERENCES legal_agent_operation_attempt(attempt_id),
 validator_version text NOT NULL, raw_sha256 text NOT NULL,
 result jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(attempt_id,validator_version,raw_sha256)
);
