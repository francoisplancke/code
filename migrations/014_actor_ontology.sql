-- Additive ontology and immutable rule observations.
ALTER TABLE legal_actor_ref ADD COLUMN IF NOT EXISTS actor_category text;
INSERT INTO legal_actor_ref(code,label,actor_category) VALUES ('EMPLOYEUR','Employeur','PRIVATE_ROLE') ON CONFLICT(code) DO UPDATE SET actor_category=EXCLUDED.actor_category;
INSERT INTO legal_actor_ref(code,label,actor_category) VALUES ('SALARIE','Salarié','PRIVATE_ROLE') ON CONFLICT(code) DO UPDATE SET actor_category=EXCLUDED.actor_category;
INSERT INTO legal_actor_ref(code,label,actor_category) VALUES ('TRAVAILLEUR','Travailleur','PRIVATE_ROLE') ON CONFLICT(code) DO UPDATE SET actor_category=EXCLUDED.actor_category;
INSERT INTO legal_actor_ref(code,label,actor_category) VALUES ('FABRICANT','Fabricant','PRIVATE_ROLE') ON CONFLICT(code) DO UPDATE SET actor_category=EXCLUDED.actor_category;
INSERT INTO legal_actor_ref(code,label,actor_category) VALUES ('IMPORTATEUR','Importateur','PRIVATE_ROLE') ON CONFLICT(code) DO UPDATE SET actor_category=EXCLUDED.actor_category;
INSERT INTO legal_actor_ref(code,label,actor_category) VALUES ('DISTRIBUTEUR','Distributeur','PRIVATE_ROLE') ON CONFLICT(code) DO UPDATE SET actor_category=EXCLUDED.actor_category;
INSERT INTO legal_actor_ref(code,label,actor_category) VALUES ('EXPLOITANT','Exploitant','PRIVATE_ROLE') ON CONFLICT(code) DO UPDATE SET actor_category=EXCLUDED.actor_category;
INSERT INTO legal_actor_ref(code,label,actor_category) VALUES ('PRESTATAIRE','Prestataire','PRIVATE_ROLE') ON CONFLICT(code) DO UPDATE SET actor_category=EXCLUDED.actor_category;
INSERT INTO legal_actor_ref(code,label,actor_category) VALUES ('CONSOMMATEUR','Consommateur','PRIVATE_ROLE') ON CONFLICT(code) DO UPDATE SET actor_category=EXCLUDED.actor_category;
INSERT INTO legal_actor_ref(code,label,actor_category) VALUES ('ENTREPRISE','Entreprise','ORGANISATION') ON CONFLICT(code) DO UPDATE SET actor_category=EXCLUDED.actor_category;
INSERT INTO legal_actor_ref(code,label,actor_category) VALUES ('ENTREPRISE_UTILISATRICE','Entreprise utilisatrice','ORGANISATION') ON CONFLICT(code) DO UPDATE SET actor_category=EXCLUDED.actor_category;
INSERT INTO legal_actor_ref(code,label,actor_category) VALUES ('CHEF_ETABLISSEMENT','Chef d’établissement','PRIVATE_ROLE') ON CONFLICT(code) DO UPDATE SET actor_category=EXCLUDED.actor_category;
INSERT INTO legal_actor_ref(code,label,actor_category) VALUES ('AUTORITE_COMPETENTE','Autorité compétente','PUBLIC_ROLE') ON CONFLICT(code) DO UPDATE SET actor_category=EXCLUDED.actor_category;
INSERT INTO legal_actor_ref(code,label,actor_category) VALUES ('COLLECTIVITE','Collectivité territoriale','PUBLIC_ROLE') ON CONFLICT(code) DO UPDATE SET actor_category=EXCLUDED.actor_category;
INSERT INTO legal_actor_ref(code,label,actor_category) VALUES ('ETAT_MEMBRE','État membre','PUBLIC_ROLE') ON CONFLICT(code) DO UPDATE SET actor_category=EXCLUDED.actor_category;
INSERT INTO legal_actor_ref(code,label,actor_category) VALUES ('PREFET','Préfet','PUBLIC_ROLE') ON CONFLICT(code) DO UPDATE SET actor_category=EXCLUDED.actor_category;
INSERT INTO legal_actor_ref(code,label,actor_category) VALUES ('MINISTRE','Ministre','PUBLIC_ROLE') ON CONFLICT(code) DO UPDATE SET actor_category=EXCLUDED.actor_category;
CREATE TABLE IF NOT EXISTS legal_actor_normalization (
 normalization_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 obligation_id uuid NOT NULL REFERENCES legal_obligation(obligation_id) ON DELETE CASCADE,
 mapping_version text NOT NULL,
 source_checksum text NOT NULL,
 actor_original text,
 status text NOT NULL CHECK(status IN ('MAPPED','MISSING','UNRESOLVED')),
 actor_code text REFERENCES legal_actor_ref(code),
 legal_role text NOT NULL CHECK(legal_role IN ('UNDETERMINED','DUTY_BEARER','BENEFICIARY','RECIPIENT','AUTHORITY')),
 evidence jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 CHECK ((status='MAPPED') = (actor_code IS NOT NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS legal_actor_normalization_identity ON legal_actor_normalization
 (obligation_id,mapping_version,source_checksum,coalesce(actor_original,''), (actor_original IS NULL));
CREATE INDEX IF NOT EXISTS legal_actor_normalization_status ON legal_actor_normalization(mapping_version,status);
