"""R7.5.0: deterministic, replayable indexing of *candidate* obligations."""
from __future__ import annotations
from .actor_ontology import CONCEPTS, VERSION as MAPPING_VERSION, classify, normalize

INDEX_VERSION = 'r7.6.2-index-v1'
ACTOR_ALIASES = {code: data[2] for code,data in CONCEPTS.items()}

def actor_codes(value: str | None) -> list[str]:
    result = classify(value)
    return [result.actor_code] if result.actor_code else []


def flatten_json_list(value) -> str:
    if not isinstance(value, list):
        return ''
    return ' ; '.join(item for item in value if isinstance(item, str))


def search_document(actor, modality, action, obj, conditions, exceptions) -> str:
    return '\n'.join(x for x in (actor, modality, action, obj, flatten_json_list(conditions), flatten_json_list(exceptions)) if x)


def source_parts(row: dict) -> tuple[str, str | None, str | None, str | None, object]:
    """Return (source_id, label, title, kind, date) from joined row."""
    if row['jurisdiction'] == 'EU':
        return (row['eu_provision_id'], row['eu_label'], row['eu_title'], row['eu_kind'], row['eu_date'])
    return (row['fr_source_id'] or str(row['legi_version_id']), row['fr_numero'], row['fr_title'], row['fr_kind'], row['fr_date'])
