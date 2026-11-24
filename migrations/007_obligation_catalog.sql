-- R7.5.0: derived search catalog; never changes extraction or legal review.
CREATE TABLE IF NOT EXISTS legal_actor_ref (
 code text PRIMARY KEY, label text NOT NULL, description text
);
INSERT INTO legal_actor_ref(code,label) VALUES
 ('EMPLOYEUR','Employeur'),('SALARIE','Salarié'),('FABRICANT','Fabricant'),
 ('IMPORTATEUR','Importateur'),('DISTRIBUTEUR','Distributeur'),
 ('EXPLOITANT','Exploitant'),('PRESTATAIRE','Prestataire'),
 ('AUTORITE_COMPETENTE','Autorité compétente'),('COLLECTIVITE','Collectivité territoriale'),
 ('CONSOMMATEUR','Consommateur') ON CONFLICT (code) DO NOTHING;

CREATE TABLE IF NOT EXISTS legal_obligation_search (
 obligation_id uuid PRIMARY KEY REFERENCES legal_obligation(obligation_id) ON DELETE CASCADE,
 jurisdiction text NOT NULL CHECK (jurisdiction IN ('EU','FR')),
 modality text NOT NULL,
 review_status text NOT NULL,
 confidence numeric(4,3),
 actor_original text,
 action text NOT NULL,
 object text,
 conditions_text text NOT NULL DEFAULT '',
 exceptions_text text NOT NULL DEFAULT '',
 source_id text NOT NULL,
 source_label text,
 source_title text,
 source_kind text,
 source_date date,
 source_checksum text NOT NULL,
 search_text text NOT NULL,
 search_vector tsvector GENERATED ALWAYS AS (to_tsvector('french', coalesce(search_text,''))) STORED,
 index_version text NOT NULL,
 indexed_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS legal_obligation_search_fts_idx ON legal_obligation_search USING GIN(search_vector);
CREATE INDEX IF NOT EXISTS legal_obligation_search_facets_idx ON legal_obligation_search(jurisdiction,modality,review_status);
CREATE INDEX IF NOT EXISTS legal_obligation_search_source_idx ON legal_obligation_search(jurisdiction,source_id);
CREATE TABLE IF NOT EXISTS legal_obligation_actor (
 obligation_id uuid NOT NULL REFERENCES legal_obligation(obligation_id) ON DELETE CASCADE,
 actor_code text NOT NULL REFERENCES legal_actor_ref(code),
 method text NOT NULL CHECK(method IN ('RULE','HUMAN')),
 mapping_version text NOT NULL,
 PRIMARY KEY (obligation_id, actor_code)
);
CREATE INDEX IF NOT EXISTS legal_obligation_actor_code_idx ON legal_obligation_actor(actor_code,obligation_id);
COMMENT ON TABLE legal_obligation_search IS 'Rebuildable R7.5.0 read index of candidate obligations, not legal findings';
