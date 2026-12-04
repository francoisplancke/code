-- Existing observations have unknown endpoint/revision: never guess their cache key.
ALTER TABLE legal_extraction_attempt ADD COLUMN IF NOT EXISTS cache_key text;
CREATE INDEX IF NOT EXISTS legal_extraction_attempt_cache_idx
 ON legal_extraction_attempt(cache_key, finished_at DESC)
 WHERE status IN ('SUCCESS','EMPTY') AND cache_key IS NOT NULL;
