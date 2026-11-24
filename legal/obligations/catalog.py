"""R7.5.0: deterministic, replayable indexing of *candidate* obligations."""
from __future__ import annotations
import re
import unicodedata

INDEX_VERSION = 'r7.5.0-index-v1'
MAPPING_VERSION = 'r7.5.0-actors-v1'

# Intentionally conservative: no fuzzy or substring role inference.
ACTOR_ALIASES = {
    'EMPLOYEUR': ('employeur', 'employeurs', 'l employeur', 'les employeurs', 'tout employeur', 'un employeur'),
    'SALARIE': ('salarie', 'salaries', 'le salarie', 'les salaries', 'tout salarie'),
    'FABRICANT': ('fabricant', 'fabricants', 'le fabricant', 'les fabricants', 'tout fabricant'),
    'IMPORTATEUR': ('importateur', 'importateurs', 'l importateur', 'les importateurs'),
    'DISTRIBUTEUR': ('distributeur', 'distributeurs', 'le distributeur', 'les distributeurs'),
    'EXPLOITANT': ('exploitant', 'exploitants', 'l exploitant', 'les exploitants'),
    'PRESTATAIRE': ('prestataire', 'prestataires', 'le prestataire', 'les prestataires'),
    'AUTORITE_COMPETENTE': ('autorite competente', 'l autorite competente', 'les autorites competentes'),
    'COLLECTIVITE': ('collectivite territoriale', 'collectivites territoriales', 'la collectivite territoriale'),
    'CONSOMMATEUR': ('consommateur', 'consommateurs', 'le consommateur', 'les consommateurs'),
}

def normalize(value: str | None) -> str:
    if not value:
        return ''
    value = ''.join(ch for ch in unicodedata.normalize('NFKD', value.lower()) if not unicodedata.combining(ch))
    return ' '.join(re.findall(r'[a-z0-9]+', value))

_ALIAS_MAP = {normalize(alias): code for code, aliases in ACTOR_ALIASES.items() for alias in aliases}

def actor_codes(value: str | None) -> list[str]:
    """Only unambiguous, exact actor phrases; unknowns remain unmapped."""
    code = _ALIAS_MAP.get(normalize(value))
    return [code] if code else []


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
