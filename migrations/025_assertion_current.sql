BEGIN;
-- Explicit publication of the latest successfully built snapshot, per source.
CREATE TABLE IF NOT EXISTS legal_assertion_current_group (
 group_id uuid PRIMARY KEY REFERENCES legal_assertion_group(group_id),
 jurisdiction text NOT NULL CHECK (jurisdiction IN ('EU','FR')),
 source_id text NOT NULL
);
CREATE INDEX IF NOT EXISTS legal_assertion_current_scope ON legal_assertion_current_group(jurisdiction,source_id);
CREATE OR REPLACE VIEW legal_assertion_group_current AS
 SELECT g.* FROM legal_assertion_group g JOIN legal_assertion_current_group c USING(group_id);
COMMIT;
