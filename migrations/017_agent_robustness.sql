CREATE TABLE IF NOT EXISTS legal_llm_revalidation (
 scope text NOT NULL CHECK(scope IN ('actor','reconciliation')),
 attempt_id uuid NOT NULL,
 validator_version text NOT NULL,
 raw_sha256 text NOT NULL,
 status text NOT NULL CHECK(status IN ('SUCCESS','PARTIAL','FAILED_VALIDATION')),
 result jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(scope,attempt_id,validator_version,raw_sha256)
);
