"""Build a reviewable EU–FR dossier without model calls."""
from collections import defaultdict
from datetime import date
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, InvalidOperation, localcontext

from .assertion_provenance import verify
from .assertion_schema import FIELDS
from .reconciliation import canonical

VERSION = 'r7.6.4-lot3-v1'
CLASSIFICATIONS = {
    'INDETERMINATE', 'CORRESPONDENCE', 'FR_ADDITION', 'FR_EXTENSION',
    'NATIONAL_IMPLEMENTATION_CHOICE', 'AUTONOMOUS_NATIONAL_RULE',
}


def required_text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{field}: texte obligatoire')
    return value


def summarize(group):
    """Keep distinct JSON values and retain each assertion's documentary provenance."""
    candidates = defaultdict(list)
    for assertion in group['assertions']:
        evidence_status = verify(group['source_text'], group['source_checksum'], assertion['evidence'])
        candidates[canonical(assertion['value'])].append(dict(assertion, evidence_status=evidence_status))

    alternatives = [
        {'value': items[0]['value'], 'assertions': items}
        for _, items in sorted(candidates.items())
    ]
    diagnoses = sorted({
        code for item in group['result']['diagnostics'] for code in item['codes']
    })
    uncertainty = set(diagnoses)
    if len(alternatives) > 1:
        uncertainty.add('COMPETING_VALUES')
    if any(a['evidence_status'] != 'EXACT' for items in candidates.values() for a in items):
        uncertainty.add('UNVERIFIED_EVIDENCE')

    # Candidate-level excerpts do not by themselves establish actor roles or time rules.
    blocking = uncertainty - {'DIMENSION_NOT_ASSESSED'}
    eligible = group['dimension'] in set(FIELDS.values()) - {'ACTOR', 'DEADLINE'}
    provisional = alternatives[0]['value'] if eligible and len(alternatives) == 1 and not blocking else None
    return {
        **{key: group[key] for key in (
            'group_id', 'jurisdiction', 'source_id', 'source_checksum', 'obligation_id', 'dimension',
        )},
        'source_text': group['source_text'],
        'alternatives': alternatives,
        'provisional_value': provisional,
        'actor_sets': group['result'].get('actor_sets', []),
        'comparisons': group['result']['relations'],
        'uncertainties': sorted(uncertainty),
        'review_status': 'REVIEW_REQUIRED',
    }


def evidence_ids(groups):
    return {
        g['group_id'] for g in groups
        if any(a['evidence_status'] == 'EXACT'
               for alternative in g['alternatives'] for a in alternative['assertions'])
    }


def references(value, allowed, field):
    if (not isinstance(value, list) or not value
            or any(not isinstance(item, str) or item not in allowed for item in value)):
        raise ValueError(f'{field}: références aux groupes avec preuve exacte requises')
    return sorted(set(value))


def number(value, field):
    if type(value) not in (str, int):
        raise ValueError(f'{field}: fournir un entier ou une chaîne décimale')
    try:
        result = Decimal(value)
    except InvalidOperation as error:
        raise ValueError(f'{field}: nombre invalide') from error
    if (not result.is_finite() or result < 0 or result > 10**12
            or result.as_tuple().exponent < -6):
        raise ValueError(f'{field}: nombre positif ou nul, six décimales au maximum, plafond 10^12')
    return result


def annual_cost(activity):
    cost = activity['cost']
    fields = ('population', 'frequency', 'active_minutes', 'hourly_rate', 'fee_per_occurrence')
    bounds = {}
    for field in fields:
        pair = cost.get(field)
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError(f'{field}: fourchette [basse, haute] requise')
        lower, upper = [number(value, field) for value in pair]
        if lower > upper:
            raise ValueError(f'{field}: bornes inversées')
        bounds[field] = lower, upper
    totals = []
    for side in range(2):
        population, frequency, minutes, rate, fee = (bounds[field][side] for field in fields)
        totals.append(population * frequency * (minutes * rate / 60 + fee))
    return totals


def scenario(activities, allowed):
    if not isinstance(activities, list):
        raise ValueError('activités: liste requise')
    by_id = {}
    for item in activities:
        key = required_text(item['id'], 'activité.id')
        if key in by_id:
            raise ValueError(f'activité dupliquée: {key}')
        for field in ('label', 'actor', 'trigger', 'assumptions'):
            required_text(item.get(field), f'{key}.{field}')
        proof = references(item.get('evidence_groups'), allowed, f'{key}.evidence_groups')
        dependencies = item.get('after', [])
        if not isinstance(dependencies, list) or any(not isinstance(dep, str) for dep in dependencies):
            raise ValueError(f'{key}.after: liste d’identifiants requise')
        by_id[key] = (dict(item, evidence_groups=proof, after=sorted(set(dependencies))), annual_cost(item))
    remaining = set(by_id)
    ordered = []
    while remaining:
        ready = sorted(key for key in remaining if set(by_id[key][0]['after']) <= set(ordered))
        if not ready:
            raise ValueError('dépendance absente ou cycle dans les activités')
        ordered.extend(ready)
        remaining.difference_update(ready)
    totals = [sum((cost[side] for _, cost in by_id.values()), Decimal(0)) for side in range(2)]
    return [by_id[key][0] for key in ordered], totals


def describe_changes(current, simplified):
    before = {item['id']: item for item in current}
    after = {item['id']: item for item in simplified}
    return {
        'removed': sorted(before.keys() - after.keys()),
        'added': sorted(after.keys() - before.keys()),
        'modified': sorted(key for key in before.keys() & after.keys() if before[key] != after[key]),
    }


def rounded_bounds(values):
    cent = Decimal('0.01')
    return [format(value.quantize(cent, rounding=rounding), 'f')
            for value, rounding in zip(values, (ROUND_FLOOR, ROUND_CEILING))]


def build_dossier(spec, groups):
    dossier_id = required_text(spec.get('dossier_id'), 'dossier_id')
    dossier_date = required_text(spec.get('as_of'), 'as_of')
    if date.fromisoformat(dossier_date).isoformat() != dossier_date:
        raise ValueError('as_of: date ISO AAAA-MM-JJ requise')
    scope_reference = required_text(spec.get('scope_reference'), 'scope_reference')
    snapshots = [summarize(g) for g in sorted(groups, key=lambda group: group['group_id'])]
    eu = evidence_ids(g for g in snapshots if g['jurisdiction'] == 'EU')
    fr = evidence_ids(g for g in snapshots if g['jurisdiction'] == 'FR')

    comparison = spec['comparison']
    classification = comparison.get('classification', 'INDETERMINATE')
    if classification not in CLASSIFICATIONS:
        raise ValueError('classification inconnue')
    comparison = dict(
        comparison, classification=classification,
        rationale=required_text(comparison.get('rationale'), 'comparison.rationale'),
        eu_groups=references(comparison.get('eu_groups'), eu, 'comparison.eu_groups'),
        fr_groups=references(comparison.get('fr_groups'), fr, 'comparison.fr_groups'),
    )
    benefits = required_text(spec.get('benefits_and_risks'), 'benefits_and_risks')
    required_text(spec.get('cost_basis'), 'cost_basis')
    with localcontext() as context:
        context.prec = 70
        current, current_cost = scenario(spec['current'], fr)
        if not current:
            raise ValueError('au moins une activité du scénario actuel est requise')
        simplified, simplified_cost = scenario(spec['simplified'], eu | fr)
        savings = (current_cost[0] - simplified_cost[1], current_cost[1] - simplified_cost[0])
        cost = {'currency': 'EUR', 'period': 'year', 'basis': spec['cost_basis'],
                'current': rounded_bounds(current_cost), 'simplified': rounded_bounds(simplified_cost),
                'savings': rounded_bounds(savings)}
    return dict(dossier_id=dossier_id, as_of=dossier_date, scope_reference=scope_reference,
                version=VERSION, review_status='REVIEW_REQUIRED', comparison=comparison,
                groups=snapshots, current=current, simplified=simplified,
                activity_changes=describe_changes(current, simplified),
                benefits_and_risks=benefits, annual_cost=cost)
