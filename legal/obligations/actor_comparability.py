"""Compare actor properties, not JSON representations. No semantic adjudication."""
from collections import defaultdict
from .assertion_comparison import normalize


def properties(a):
    v=a['value']; v={'label':v} if isinstance(v,str) else v if isinstance(v,dict) else {}
    n=v.get('normalization') or {}
    def known(x):
        return x if isinstance(x,str) and x.strip() and normalize(x) not in ('unknown','undetermined','unresolved') else None
    condition=known(v.get('condition'))
    if normalize(condition) in ('obligation','permission','prohibition'): condition=None
    return dict(label=known(v.get('label')),role=known(v.get('role')),condition=condition,
                concept=known(n.get('actor_code')) if n.get('status')=='MAPPED' else None,
                qualifier=known(n.get('qualifier')),
                ontology_version=known(a['provenance'].get('ontology_version')))


def compare_properties(a,b):
    x,y=properties(a),properties(b); fields={}; codes=[]
    for k in ('label','concept','role','condition','qualifier'):
        l,r=x[k],y[k]
        if k in ('concept','qualifier') and (not x['ontology_version'] or x['ontology_version']!=y['ontology_version']): status='INSUFFICIENT_INFORMATION'
        elif l is None and r is None: status='INSUFFICIENT_INFORMATION'
        elif l is None or r is None: status='INFORMATION_ENRICHMENT'
        else: status='AGREEMENT' if normalize(l)==normalize(r) else 'DIFFERENCE'
        fields[k]=dict(a=l,b=r,status=status)
    same=fields['label']['status']=='AGREEMENT'
    if same: codes.append('ACTOR_IDENTITY_AGREEMENT')
    elif fields['label']['status']=='DIFFERENCE': codes.append('ACTOR_IDENTITY_DIFFERENCE')
    if fields['concept']['status']=='AGREEMENT': codes.append('ONTOLOGY_CONCEPT_AGREEMENT')
    if same:
        for k,c in [('role','ROLE_DIVERGENCE'),('condition','SCOPE_DIVERGENCE'),('qualifier','QUALIFIER_DIVERGENCE')]:
            if fields[k]['status']=='DIFFERENCE': codes.append(c)
        if any(f['status']=='INFORMATION_ENRICHMENT' for f in fields.values()): codes.append('INFORMATION_ENRICHMENT')
        if any(f['status']!='AGREEMENT' for f in fields.values()): codes.append('PARTIAL_AGREEMENT')
    if any(f['status']=='INSUFFICIENT_INFORMATION' for f in fields.values()): codes.append('INSUFFICIENT_INFORMATION')
    return codes or ['INSUFFICIENT_INFORMATION'],fields


def actor_sets(members):
    buckets=defaultdict(list)
    for a in members:
        p=a['provenance']; key=p.get('attempt_id') if p.get('operation')=='ACTOR_RESOLUTION' else None
        buckets[('attempt',key) if key else ('assertion',str(a['assertion_id']))].append(a)
    result=[]
    for (kind,key),items in sorted(buckets.items()):
        items.sort(key=lambda a:(a['provenance'].get('section',''),a['provenance'].get('item_index',0),str(a['assertion_id'])))
        logics={a['provenance'].get('group_logic') for a in items}
        logic=next(iter(logics)) if len(logics)==1 else None
        result.append(dict(origin=kind,origin_id=key,logic=logic if logic in ('AND','OR') else 'UNKNOWN',
                           members=[str(a['assertion_id']) for a in items],
                           complete=False, # projected items cannot prove completeness
                           branches=[dict(assertion_id=str(a['assertion_id']),properties=properties(a),section=a['provenance'].get('section')) for a in items]))
    return result


def compare_sets(sets):
    """Logic comparison only for matching observed branch identities, not individual actors."""
    from itertools import combinations
    def labels(s):
        return sorted(normalize(b['properties']['label']) or '' for b in s['branches'])
    result=[]
    for a,b in combinations(sets,2):
        x,y=labels(a),labels(b)
        if len(x)<2 or x!=y or '' in x or len(set(x))!=len(x):
            code='INSUFFICIENT_INFORMATION'
        elif 'UNKNOWN' in (a['logic'],b['logic']): code='INSUFFICIENT_INFORMATION'
        elif a['logic']!=b['logic']: code='LOGIC_DIVERGENCE'
        else: code='OBSERVED_LOGIC_AGREEMENT'
        result.append(dict(a=a['origin_id'],b=b['origin_id'],classification=code,semantic_review_required=True))
    return result
