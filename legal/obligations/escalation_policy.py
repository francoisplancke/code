"""Plan independent secondary audits only; no network."""
from .specialized import digest
from .observation_compare import VERSION

def secondary(report):
    obs=report['observations']; remote=[o for o in obs if o['provider']=='deepseek']
    if not remote or any(o['provider']=='gemini' for o in obs): return None
    codes={c for r in report['risks'] if r['attempt_id'] in {o['attempt_id'] for o in remote} for c in r['codes']}
    differences=any(p['classification']!='STRUCTURED_AGREEMENT' for p in report['comparisons'])
    severe=codes & {'IMPLICIT_NORMATIVITY_RISK','ACTOR_LOGIC_RISK','ACTOR_ROLE_RISK','STRUCTURAL_INCOMPLETE'}
    if not (codes or differences): return None
    t=report['task']; priority=100 if severe else 90 if 'ATOMICITY_REVIEW' in codes else 70
    j=dict(task=t,provider='gemini',motive='QUALITY_AUDIT',policy='ADAPTIVE',policy_version=VERSION,priority=priority,signals=sorted(codes|({'CROSS_PROVIDER_DIFFERENCE'} if differences else set())),attempt_ids=[o['attempt_id'] for o in obs])
    j['fingerprint']=digest([VERSION,'gemini',t]); return j
