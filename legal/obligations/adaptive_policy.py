"""Planning only: no provider configuration, network or execution."""
from .specialized import digest, plan
from .semantic_risk import diagnose, VERSION as RISK_VERSION
VERSION='r7.6.3.2-policy-v1'
POLICIES=('LOCAL_ONLY','ADAPTIVE','HIGH_RECALL','BENCHMARK')


def build(data, attempts, policy):
    if policy not in POLICIES: raise ValueError('policy')
    tasks,_=plan(data)
    def identity(t): return (t['operation'],tuple(str(c['obligation_id']) for c in t['candidates']))
    def candidate_key(c):
        return digest({k:v for k,v in c.items() if k not in ('id','normalization','local_proposals')})
    current={str(c['obligation_id']):candidate_key(c) for c in data['candidates']}
    eligible=[a for a in attempts if a['input'].get('text')==data['text'] and a['input'].get('source_checksum')==data['source_checksum'] and all(current.get(str(c['obligation_id']))==candidate_key(c) for c in a['input']['candidates']) and a['status'] not in ('RUNNING','RECEIVED')]
    diagnostics=[]; jobs=[]
    for a in eligible:
        risks=diagnose(a,data,eligible)
        diagnostics.append(dict(attempt_id=str(a['attempt_id']),risks=risks,version=RISK_VERSION))
    by_attempt={d['attempt_id']:d['risks'] for d in diagnostics}
    for t in tasks:
        history=[a for a in eligible if identity(a['input'])==identity(t)]
        modern=[a for a in history if a['input'].get('lot3') and a['input'].get('provider','local')=='local']
        risks=[r for a in modern for r in by_attempt[str(a['attempt_id'])]]
        codes=sorted({r['code'] for r in risks})
        success=any(a['status']=='SUCCESS' for a in modern)
        persistent=not success and any(a['input'].get('correction') and a['status'] in ('PARTIAL','FAILED_VALIDATION','TRUNCATED') for a in modern)
        def job(provider, motive, priority):
            payload=dict(task=t,policy=policy,policy_version=VERSION,provider=provider,motive=motive)
            jobs.append(dict(fingerprint=digest(payload),provider=provider,motive=motive,priority=priority,task=t,policy=policy,policy_version=VERSION,signals=codes,attempt_ids=[str(a['attempt_id']) for a in modern]))
        if not modern:
            job('local','COMPLEMENT',60 if t['operation']=='PAIR_RELATION' else 50)
        elif not success and not persistent and not any(a['status']=='DEFERRED_CONTEXT' for a in modern):
            job('local','FALLBACK',80)
        if policy=='LOCAL_ONLY': continue
        if persistent: job('deepseek','FALLBACK',100)
        elif success and codes: job('deepseek','QUALITY_AUDIT',90 if any(c in codes for c in ('UNSUPPORTED_CONDITION_RISK','ACTOR_ROLE_RISK','ACTOR_LOGIC_RISK','QUALIFIER_LOSS_RISK')) else 70)
        elif policy in ('HIGH_RECALL','BENCHMARK'): job('deepseek','COMPLEMENT',50)
        if policy=='BENCHMARK': job('gemini','COMPLEMENT',50)
    return diagnostics,sorted(jobs,key=lambda j:(-j['priority'],j['fingerprint']))
