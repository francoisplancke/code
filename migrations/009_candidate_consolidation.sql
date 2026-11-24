-- R7.5.1.1: non-destructive candidate consolidation; no legal equivalence assertion.
CREATE TABLE IF NOT EXISTS legal_obligation_candidate_group (
 group_id text PRIMARY KEY,
 jurisdiction text NOT NULL CHECK (jurisdiction IN ('EU','FR')),
 source_id text NOT NULL,
 source_checksum text NOT NULL,
 grouping_version text NOT NULL,
 member_count integer NOT NULL CHECK (member_count > 0),
 provider_count integer NOT NULL CHECK (provider_count > 0),
 providers jsonb NOT NULL DEFAULT '[]'::jsonb,
 updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS legal_obligation_candidate_group_source_idx
 ON legal_obligation_candidate_group(jurisdiction,source_id,source_checksum);
CREATE TABLE IF NOT EXISTS legal_obligation_candidate_member (
 obligation_id uuid PRIMARY KEY REFERENCES legal_obligation(obligation_id) ON DELETE CASCADE,
 group_id text NOT NULL REFERENCES legal_obligation_candidate_group(group_id) ON DELETE CASCADE,
 provider text NOT NULL
);
CREATE INDEX IF NOT EXISTS legal_obligation_candidate_member_group_idx
 ON legal_obligation_candidate_member(group_id);
COMMENT ON TABLE legal_obligation_candidate_group IS 'Exact-field grouping of stored valid candidates, not legal equivalence or completeness';
