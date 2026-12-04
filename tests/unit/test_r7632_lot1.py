from legal.obligations.adaptive_policy import build
from legal.obligations.specialized import plan
from legal.obligations.semantic_risk import candidate_risks, diagnose
from legal.obligations.gap_comparison import compare

S1="Les arrêtés sont publiés deux mois au moins avant le dépôt."
S2="Ils sont affichés dans les locaux."

def data():
    cs=[dict(id='c1',obligation_id='a',action='publier',source_excerpt=S1),dict(id='c2',obligation_id='b',action='publier les arrêtés',source_excerpt=S1),dict(id='c3',obligation_id='c',action='afficher',source_excerpt=S2,conditions=['matériel de communication'],deadline='deux mois')]
    return dict(jurisdiction='FR',source_id='x',source_checksum='hash',text=S1+'\n\n'+S2,candidates=cs,concepts=[],ontology_version='v',matches=[])

def attempt(t,aid,status='SUCCESS',correction=None):
    return dict(attempt_id=aid,operation=t['operation'],input=dict(t,lot3=True,correction=correction),status=status,raw_response='{"status":"UNRESOLVED"}',result={'accepted':{'reviews':[{'status':'UNRESOLVED','reason':S1,'evidence':[{'id':'S1','text':S1}]}]}})

def test_pairs_without_matches():
    ts,_=plan(data()); assert [[c['id'] for c in t['candidates']] for t in ts if t['operation']=='PAIR_RELATION']==[['c1','c2']]

def test_risks():
    d=data(); assert {r['code'] for r in candidate_risks(d['candidates'][2],d['text'])}=={'UNSUPPORTED_CONDITION_RISK','DEADLINE_TRANSFER_RISK','QUALIFIER_LOSS_RISK'}

def test_gap():
    assert compare({'action':'Publier','evidence':[{'id':'S2'}]},data())=={'candidate_ids':['a'],'alignment_mismatch':True}

def test_stagnation():
    d=data(); ts,_=plan(d); a=attempt(ts[0],'1'); b=attempt(ts[1],'2'); assert {'CROSS_CANDIDATE_STAGNATION','QUOTE_ONLY_REASON','UNRESOLVED_ASSESSMENT'} <= {r['code'] for r in diagnose(a,d,[b])}

def test_policy():
    d=data(); ts,_=plan(d); a=attempt(ts[0],'1','PARTIAL'); b=attempt(ts[0],'2','PARTIAL',{'retry':True}); c=attempt(ts[1],'3'); ds,js=build(d,[a,b,c],'ADAPTIVE'); assert any(j['provider']=='deepseek' and j['motive']=='FALLBACK' for j in js); assert any(j['motive']=='QUALITY_AUDIT' for j in js); assert all(j['provider']=='local' for j in build(d,[a,b,c],'LOCAL_ONLY')[1]); assert js==build(d,[a,b,c],'ADAPTIVE')[1]

def test_stale_candidate():
    d=data(); ts,_=plan(d); a=attempt(ts[0],'1'); d['candidates'][0]=dict(d['candidates'][0],action='autre'); assert not build(d,[a],'ADAPTIVE')[0]
