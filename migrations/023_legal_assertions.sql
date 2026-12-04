BEGIN;
CREATE TABLE IF NOT EXISTS legal_obligation_assertion (
 assertion_id uuid PRIMARY KEY,
 fingerprint text NOT NULL UNIQUE,
 jurisdiction text NOT NULL CHECK (jurisdiction IN ('EU','FR')),
 source_id text NOT NULL,
 source_checksum text NOT NULL,
 obligation_id uuid REFERENCES legal_obligation(obligation_id),
 dimension text NOT NULL,
 value jsonb NOT NULL,
 assertion_kind text NOT NULL CHECK (assertion_kind IN ('EXTRACTED','PROPOSED','OBSERVATION')),
 evidence jsonb NOT NULL,
 evidence_status text NOT NULL CHECK (evidence_status IN ('EXACT','UNVERIFIED','STALE_SOURCE')),
 provenance jsonb NOT NULL,
 assertion_version text NOT NULL,
 semantic_review_required boolean NOT NULL DEFAULT true CHECK (semantic_review_required),
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS legal_assertion_source_idx ON legal_obligation_assertion(jurisdiction,source_id,source_checksum,dimension);
CREATE INDEX IF NOT EXISTS legal_assertion_candidate_idx ON legal_obligation_assertion(obligation_id);
COMMIT;
