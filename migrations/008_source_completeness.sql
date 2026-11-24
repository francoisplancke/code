-- R7.5.1: independent source coverage and deferred legal completeness.
CREATE TABLE IF NOT EXISTS legal_source_completeness (
 jurisdiction text NOT NULL CHECK (jurisdiction IN ('EU','FR')),
 source_id text NOT NULL,
 source_checksum text NOT NULL,
 extraction_policy_version text NOT NULL,
 processing_status text NOT NULL DEFAULT 'NOT_STARTED' CHECK (processing_status IN
   ('NOT_STARTED','PROCESSING','PROCESSED_FULL','PROCESSED_PARTIAL','FAILED')),
 completeness_status text NOT NULL DEFAULT 'NOT_ASSESSED' CHECK (completeness_status IN
   ('NOT_ASSESSED','ASSESSING','PARTIAL','COMPLETE_CANDIDATE','VERIFIED_COMPLETE','INDETERMINATE')),
 source_length integer NOT NULL CHECK (source_length >= 0),
 processed_chars integer NOT NULL DEFAULT 0 CHECK (processed_chars >= 0),
 cascade_status text,
 assessment_method text,
 assessment_version text,
 assessed_at timestamptz,
 assessment_details jsonb NOT NULL DEFAULT '{}'::jsonb,
 updated_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY (jurisdiction,source_id,source_checksum,extraction_policy_version),
 CHECK (processed_chars <= source_length),
 CHECK (processing_status <> 'PROCESSED_FULL' OR processed_chars = source_length)
);
CREATE INDEX IF NOT EXISTS legal_source_completeness_status_idx
 ON legal_source_completeness(extraction_policy_version,jurisdiction,processing_status);
COMMENT ON TABLE legal_source_completeness IS 'Processing coverage is distinct from legal completeness; NOT_ASSESSED is the default, never an automatic legal verdict.';
