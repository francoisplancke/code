"""Assertions are hypotheses, not adjudicated legal facts."""
VERSION = 'r7.6.4-lot1-v1'
FIELDS = dict(actor='ACTOR', modality='MODALITY', action='ACTION', object='OBJECT',
              conditions='CONDITION', exceptions='EXCEPTION', deadline='DEADLINE',
              frequency='FREQUENCY', threshold='THRESHOLD', territorial_scope='TERRITORIAL_SCOPE',
              temporal_scope='TEMPORAL_SCOPE')
DIMENSIONS = set(FIELDS.values()) | {'ACTOR_ROLE','ACTOR_LOGIC','LEGAL_REFERENCE','CANDIDATE_REVIEW','CONDITION_CHECK','PAIR_RELATION','GAP_ACTION','REFERENCE_REQUEST'}
