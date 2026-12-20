BEGIN;

CREATE TABLE IF NOT EXISTS legal_extraction_recovered_publication (
    validation_fingerprint text NOT NULL REFERENCES legal_extraction_revalidation(fingerprint),
    candidate_index integer NOT NULL CHECK (candidate_index >= 0),
    obligation_id uuid NOT NULL REFERENCES legal_obligation(obligation_id),
    reviewer text NOT NULL CHECK (btrim(reviewer) <> ''),
    review_note text NOT NULL CHECK (btrim(review_note) <> ''),
    reused_existing boolean NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (validation_fingerprint, candidate_index)
);

COMMIT;
