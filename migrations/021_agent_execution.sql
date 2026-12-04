BEGIN;
CREATE TABLE IF NOT EXISTS legal_agent_queue_execution (
 fingerprint text PRIMARY KEY REFERENCES legal_agent_queue(fingerprint),
 attempt_id uuid REFERENCES legal_agent_operation_attempt(attempt_id),
 status text NOT NULL CHECK(status IN ('RUNNING','DONE','STALE','FAILED')),
 provider text NOT NULL, reserved_tokens bigint NOT NULL DEFAULT 0,
 reserved_cost numeric NOT NULL DEFAULT 0, details jsonb NOT NULL DEFAULT '{}',
 created_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz
);
COMMIT;
