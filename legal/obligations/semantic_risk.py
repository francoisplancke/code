"""Versioned heuristics. Absence of a signal is not legal validation."""
import re
from .evidence_alignment import norm, aligned
from .gap_comparison import compare
from .constrained import segments
from legal.llm.json_recovery import decode
from .specialized import digest
VERSION = 'r7.6.3.2-risk-v2'


def raw_key(raw):
    try:
        obj,_ = decode(raw)
        return digest(obj)
    except (ValueError,TypeError,RecursionError):
        return None


def candidate_risks(c, text):
    out=[]; full=norm(text); excerpt=norm(c.get('source_excerpt'))
    for field in ('conditions','exceptions'):
        for value in c.get(field) or []:
            if isinstance(value,str) and norm(value) and norm(value) not in full:
                out.append(dict(code='UNSUPPORTED_CONDITION_RISK',field=field,value=value))
    deadline=norm(c.get('deadline'))
    if deadline and excerpt:
        if deadline in full and deadline not in excerpt:
            out.append(dict(code='DEADLINE_TRANSFER_RISK',field='deadline'))
        if 'au moins' in full and 'au moins' not in deadline and re.search(r'\b\d+\b|\b(deux|trois|quatre|un|six|douze)\b',deadline):
            out.append(dict(code='QUALIFIER_LOSS_RISK',field='deadline'))
    return out


def diagnose(attempt, data, peers=()):
    task=attempt['input']; result=attempt.get('result') or {}; op=attempt['operation']; out=[]
    def add(code, **details):
        item=dict(code=code,**details)
        if item not in out: out.append(item)
    if attempt['status'] in ('PARTIAL','FAILED_VALIDATION','TRUNCATED'): add('STRUCTURAL_INCOMPLETE')
    key=raw_key(attempt.get('raw_response'))
    target=tuple(str(c['obligation_id']) for c in task['candidates'])
    for p in peers:
        if p['attempt_id']==attempt['attempt_id'] or p['operation']!=op or not key or raw_key(p.get('raw_response'))!=key: continue
        other=tuple(str(c['obligation_id']) for c in p['input']['candidates'])
        if target!=other: add('CROSS_CANDIDATE_STAGNATION')
        elif task.get('correction') != p['input'].get('correction'): add('CORRECTION_STAGNATION')
    for section in ('accepted','partial'):
        for kind,items in result.get(section,{}).items():
            for x in items:
                reason=norm(x.get('reason')); evidence=x.get('evidence',[]); ids={e.get('id') for e in evidence if e.get('id')}
                if reason and (reason in ('unresolved','conformité aux exigences','renvoi nécessitant une recherche','comparaison des données') or len(reason.split())<3): add('GENERIC_JUSTIFICATION')
                if reason and ('pas d instructions' in reason or 'pas d instruction' in reason or 'pas des instructions' in reason): add('PROMPT_CONFUSION')
                if reason and any(reason==norm(e.get('text')) for e in evidence): add('QUOTE_ONLY_REASON')
                if x.get('status')=='UNRESOLVED' or x.get('relation')=='UNRESOLVED': add('UNRESOLVED_ASSESSMENT')
                if len(ids)>1 and ids=={s['id'] for s in segments(data['text'])}: add('NON_SELECTIVE_EVIDENCE')
                if kind=='requests' and reason=='renvoi nécessitant une recherche': add('UNSPECIFIED_REFERENCE')
                if kind=='gaps':
                    m=compare(x,data)
                    if m['candidate_ids']: add('GAP_ALREADY_COVERED',action=x.get('action'),candidate_ids=m['candidate_ids'])
                    if m['alignment_mismatch']: add('GAP_EVIDENCE_MISMATCH',action=x.get('action'))
                if kind=='actors':
                    if (x.get('normalization') or {}).get('status')=='UNRESOLVED': add('ONTOLOGY_UNRESOLVED')
                    if x.get('role')=='RECIPIENT' and any('est assurée par' in e.get('text','').lower() for e in evidence): add('ACTOR_ROLE_RISK')
                    if result.get('logic')=='AND' and any(' ou par ' in e.get('text','').lower() for e in evidence): add('ACTOR_LOGIC_RISK')
                    if any('non affiliés' in e.get('text','').lower() for e in evidence) and 'collectivit' in norm(x.get('label')) and 'non affiliés' not in norm(x.get('label')): add('CONDITION_LOSS_RISK')
                if len(target)==1 and ids and aligned(task['candidates'][0],data['text']) and not ids.intersection(aligned(task['candidates'][0],data['text'])): add('EVIDENCE_ALIGNMENT_RISK')
    for c in task['candidates'] if op in ('CANDIDATE_REVIEW','CONDITION_CHECK','ACTOR_RESOLUTION') else []:
        for risk in candidate_risks(c,data['text']): add(risk['code'],**{k:v for k,v in risk.items() if k!='code'})
    return out
