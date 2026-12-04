from legal.obligations.observation_compare import observation, identity
from legal.obligations.escalation_policy import secondary
from legal.obligations.usage_accounting import usage

def test_proof():
    t={'operation':'CANDIDATE_REVIEW','text':'abc'}
    a={'attempt_id':'a','input':{},'status':'SUCCESS','result':{'accepted':{'reviews':[{'status':'SUPPORTED','evidence':[{'start':0,'end':3,'text':'abc'}]},{'status':'SUPPORTED','evidence':[{'start':0,'end':3,'text':'xyz'}]}]}}}
    assert len(observation(a,t)['items'])==1

def test_secondary():
    r={'task':{'operation':'ACTOR_RESOLUTION'},'observations':[{'provider':'deepseek','attempt_id':'a'}],'risks':[{'attempt_id':'a','codes':['ACTOR_LOGIC_RISK']}],'comparisons':[]}
    j=secondary(r); assert j['priority']==100 and j['provider']=='gemini'
    assert secondary(r)==j
    r['observations'].append({'provider':'gemini','attempt_id':'b'}); assert secondary(r) is None

def test_no_remote_no_audit():
    assert secondary({'observations':[{'provider':'local'}]}) is None

def test_usage():
    a={'input':{'provider':'gemini','model':'alias'},'metadata':{'model':'actual','usage':{'promptTokenCount':10,'thoughtsTokenCount':4,'totalTokenCount':20}}}
    u=usage(a); assert u['input_tokens']==10 and u['output_tokens'] is None and u['thinking_tokens']==4 and u['resolved_model']=='actual'
