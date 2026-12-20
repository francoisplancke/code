BEGIN;
CREATE TABLE IF NOT EXISTS legal_conclusion (
    fingerprint text PRIMARY KEY,
    dossier_id text NOT NULL,
    conclusion_version text NOT NULL,
    result jsonb NOT NULL CHECK (jsonb_typeof(result) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS legal_conclusion_dossier_idx
    ON legal_conclusion(dossier_id, created_at DESC, fingerprint);
COMMENT ON TABLE legal_conclusion IS
    'Versioned review dossiers. Each result embeds its source, evidence and assumption snapshots.';
COMMIT;
