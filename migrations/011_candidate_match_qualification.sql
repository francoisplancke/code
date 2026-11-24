-- R7.5.1.2.1: non-destructive, versioned review triage.
-- Prerequisite: migrations/010_candidate_matching.sql.
CREATE TABLE IF NOT EXISTS legal_obligation_candidate_match_qualification (
    qualification_id text PRIMARY KEY,
    match_id text NOT NULL REFERENCES legal_obligation_candidate_match(match_id) ON DELETE CASCADE,
    qualification_version text NOT NULL,
    category text NOT NULL CHECK (category IN (
      'POSSIBLE_EQUIVALENCE','SAME_PASSAGE_DIFFERENT_ROLE',
      'SAME_PASSAGE_DIFFERENT_DUTY','INSUFFICIENT_EVIDENCE')),
    review_priority text NOT NULL CHECK (review_priority IN ('HIGH','NORMAL')),
    flags jsonb NOT NULL CHECK (jsonb_typeof(flags)='array'),
    evidence jsonb NOT NULL CHECK (jsonb_typeof(evidence)='object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(match_id,qualification_version)
);
CREATE INDEX IF NOT EXISTS legal_obligation_match_qualification_priority_idx
 ON legal_obligation_candidate_match_qualification(qualification_version,review_priority,category);
COMMENT ON TABLE legal_obligation_candidate_match_qualification IS
 'Heuristic triage only; no assertion of legal equivalence or role attribution; no legal completeness assessment.';
