-- R7.5.1.2: auditable, non-destructive, cross-provider matching proposals.
-- Apply after 009_candidate_consolidation.sql.
CREATE TABLE IF NOT EXISTS legal_obligation_candidate_match (
    match_id text PRIMARY KEY,
    jurisdiction text NOT NULL CHECK (jurisdiction IN ('EU','FR')),
    source_id text NOT NULL,
    source_checksum text NOT NULL,
    match_version text NOT NULL,
    obligation_id_a uuid NOT NULL REFERENCES legal_obligation(obligation_id) ON DELETE CASCADE,
    obligation_id_b uuid NOT NULL REFERENCES legal_obligation(obligation_id) ON DELETE CASCADE,
    relation text NOT NULL CHECK (relation IN ('POSSIBLE_MATCH')),
    score numeric(6,4) NOT NULL CHECK (score BETWEEN 0 AND 1),
    reasons jsonb NOT NULL CHECK (jsonb_typeof(reasons) = 'array'),
    evidence jsonb NOT NULL CHECK (jsonb_typeof(evidence) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (obligation_id_a < obligation_id_b),
    UNIQUE (match_version, obligation_id_a, obligation_id_b)
);
CREATE INDEX IF NOT EXISTS legal_obligation_candidate_match_source_idx
    ON legal_obligation_candidate_match(jurisdiction, source_id, source_checksum, match_version);
CREATE INDEX IF NOT EXISTS legal_obligation_candidate_match_a_idx ON legal_obligation_candidate_match(obligation_id_a);
CREATE INDEX IF NOT EXISTS legal_obligation_candidate_match_b_idx ON legal_obligation_candidate_match(obligation_id_b);
COMMENT ON TABLE legal_obligation_candidate_match IS
    'Deterministic possible correspondence only; not legal equivalence, human review, or completeness';
