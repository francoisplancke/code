"""Offline comparison of compatible observations; never a legal verdict."""
from .specialized import digest, plan, SPECS
from .evidence_alignment import norm
from .semantic_risk import diagnose
VERSION='r7.6.3.2-compare-v1'


def identity(t):
    return digest({k:t[k] for k in ('operation','jurisdiction','source_id','source_checksum','text','candidates','ontology_version')})


def observation(a, task):
    r=a.get('result') or {}; key=SPECS[task['operation']][0]
    items=[]
    for section in ('accepted','partial'):
        for x in r.get(section,{}).get(key,[]):
            proof=x.get('evidence',[])
            if not proof or not all(isinstance(e.get('start'),int) and isinstance(e.get('end'),int) and 0<=e['start']<e['end']<=len(task['text']) and task['text'][e['start']:e['end']]==e.get('text') for e in proof): continue
            items.append({'section':section,'fields':{k:x[k] for k in ('status','relation','role','label','condition','action','reason') if k in x},'spans':sorted([e['start'],e['end']] for e in proof)})
    return {'attempt_id':str(a['attempt_id']),'provider':a['input'].get('provider','local'),'status':a['status'],'logic':r.get('logic'),'items':items}


def compare(data, attempts):
    tasks,_=plan(data); groups={identity(t):(t,[]) for t in tasks}
    for a in attempts:
        if not a['input'].get('lot3') or a['status'] not in ('SUCCESS','PARTIAL','FAILED_VALIDATION','TRUNCATED'): continue
        try: key=identity(a['input'])
        except KeyError: continue
        if key in groups: groups[key][1].append(a)
    out=[]
    for key,(task,history) in groups.items():
        if not history: continue
        obs=[observation(a,task) for a in history]
        risks=[]
        for a in history:
            codes={r['code'] for r in diagnose(a,data,history)}
            for x in observation(a,task)['items']:
                reason=norm(x['fields'].get('reason'))
                if 'verbe déontique' in reason: codes.add('IMPLICIT_NORMATIVITY_RISK')
                if ('omet' in reason or 'absente' in reason) and 'publication' in reason and 'affichage' in reason: codes.add('ATOMICITY_REVIEW')
            risks.append({'attempt_id':str(a['attempt_id']),'codes':sorted(codes)})
        pairs=[]
        for i,a in enumerate(obs):
            for b in obs[i+1:]:
                if a['provider']==b['provider']: continue
                def values(o):
                    return sorted({(k,norm(v)) for x in o['items'] if x['section']=='accepted' for k,v in x['fields'].items() if k!='reason'})
                av,bv=values(a),values(b)
                ap={tuple(s) for x in a['items'] for s in x['spans']}; bp={tuple(s) for x in b['items'] for s in x['spans']}
                pairs.append({'attempt_ids':[a['attempt_id'],b['attempt_id']],'classification':'INSUFFICIENT' if not av or not bv else 'STRUCTURED_AGREEMENT' if av==bv and a['logic']==b['logic'] else 'STRUCTURED_DIFFERENCE','left_only':sorted(set(av)-set(bv)),'right_only':sorted(set(bv)-set(av)),'new_spans_right':sorted(bp-ap),'new_spans_left':sorted(ap-bp)})
        result={'version':VERSION,'task_key':key,'task':task,'observations':obs,'risks':risks,'comparisons':pairs,'semantic_review_required':True}
        result['fingerprint']=digest(result); out.append(result)
    return out
