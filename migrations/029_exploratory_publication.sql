BEGIN;

ALTER TABLE legal_extraction_recovered_publication
    ALTER COLUMN reviewer DROP NOT NULL,
    ALTER COLUMN review_note DROP NOT NULL,
    ADD COLUMN IF NOT EXISTS publication_mode text NOT NULL DEFAULT 'MANUAL';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'legal_extraction_recovered_publication'::regclass
          AND conname = 'legal_recovered_publication_review_check'
    ) THEN
        ALTER TABLE legal_extraction_recovered_publication
            ADD CONSTRAINT legal_recovered_publication_review_check CHECK (
                (publication_mode = 'MANUAL' AND reviewer IS NOT NULL AND review_note IS NOT NULL)
                OR (publication_mode = 'EXPLORATORY' AND reviewer IS NULL AND review_note IS NULL)
            );
    END IF;
END;
$$;

COMMIT;
