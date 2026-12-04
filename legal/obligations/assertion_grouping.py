from collections import defaultdict
from itertools import combinations
import uuid
from .specialized import digest
from .assertion_comparison import compare_v21
from .actor_comparability import actor_sets, compare_sets
from .assertion_diagnostics import diagnostics
VERSION='r7.6.4-lot2.1-v1'

def groups(assertions,texts):
    superseded={a['provenance'].get('supersedes_assertion_id') for a in assertions if a['evidence_status']=='EXACT'}
    buckets=defaultdict(list)
    for a in assertions:
        if str(a['assertion_id']) in superseded: continue
        key=tuple(a[k] for k in ('jurisdiction','source_id','source_checksum','obligation_id','dimension'))
        # Source-level observations are not interchangeable obligations.
        if key[3] is None: key+= (str(a['assertion_id']),)
        buckets[key].append(a)
    for key, members in sorted(buckets.items(),key=lambda x:str(x[0])):
        members.sort(key=lambda a:str(a['assertion_id']))
        ids=[str(a['assertion_id']) for a in members]
        relations=[]
        for a,b in combinations(members,2):
            codes,fields=compare_v21(a,b)
            relations.append(dict(a=str(a['assertion_id']),b=str(b['assertion_id']),relations=codes,properties=fields))
        result=dict(members=ids,relations=relations,diagnostics=[dict(assertion_id=str(a['assertion_id']),codes=diagnostics(a,members,texts.get(key[:3]))) for a in members],semantic_review_required=True)
        if key[4]=='ACTOR':
            result['actor_sets']=actor_sets(members)
            result['actor_set_comparisons']=compare_sets(result['actor_sets'])
        scope=dict(zip(('jurisdiction','source_id','source_checksum','obligation_id','dimension'),key[:5]))
        fp=digest(dict(scope=scope,result=result,version=VERSION))
        yield dict(scope,group_id=str(uuid.uuid5(uuid.NAMESPACE_URL,'legal-group:'+fp)),fingerprint=fp,comparison_version=VERSION,result=result)
