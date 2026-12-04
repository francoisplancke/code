BEGIN;
CREATE TABLE IF NOT EXISTS legal_assertion_group (
 group_id uuid PRIMARY KEY, fingerprint text UNIQUE NOT NULL,
 jurisdiction text NOT NULL CHECK(jurisdiction IN ('EU','FR')), source_id text NOT NULL,
 source_checksum text NOT NULL, obligation_id uuid REFERENCES legal_obligation(obligation_id),
 dimension text NOT NULL, comparison_version text NOT NULL, result jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS legal_assertion_group_member (
 group_id uuid REFERENCES legal_assertion_group(group_id), assertion_id uuid REFERENCES legal_obligation_assertion(assertion_id),
 PRIMARY KEY(group_id,assertion_id));
CREATE TABLE IF NOT EXISTS legal_assertion_relation (
 group_id uuid REFERENCES legal_assertion_group(group_id), assertion_id_a uuid REFERENCES legal_obligation_assertion(assertion_id),
 assertion_id_b uuid REFERENCES legal_obligation_assertion(assertion_id), relations jsonb NOT NULL,
 PRIMARY KEY(group_id,assertion_id_a,assertion_id_b), CHECK(assertion_id_a<>assertion_id_b));
CREATE INDEX IF NOT EXISTS legal_assertion_group_scope ON legal_assertion_group(jurisdiction,source_id,source_checksum,dimension);
COMMIT;
