from collections import Counter
from .reconciliation import rows,canonical
from .assertion_grouping import groups
from .extract import checksum

def build(conn,jurisdiction=None,source_id=None,execute=False):
    if execute: conn.execute("SELECT pg_advisory_xact_lock(764021)")
    where=[]; args=[]
    for k,v in [('jurisdiction',jurisdiction),('source_id',source_id)]:
        if v: where.append('a.'+k+'=%s'); args.append(v)
    data=rows(conn,"""SELECT a.*, CASE WHEN a.jurisdiction='EU' THEN e.text ELSE v.contenu END AS source_text
      FROM legal_obligation_assertion a LEFT JOIN eu_provision e ON a.jurisdiction='EU' AND e.provision_id=a.source_id
      LEFT JOIN version v ON a.jurisdiction='FR' AND v.id::text=a.source_id"""+(' WHERE '+' AND '.join(where) if where else ''),args)
    texts={}
    for a in data:
        t=a.pop('source_text'); key=tuple(a[k] for k in ('jurisdiction','source_id','source_checksum'))
        if isinstance(t,str) and checksum(t)==key[2]: texts[key]=t
    # Serialize publication; transaction rollback preserves the previous selection.
    if execute:
        filters=[]; params=[]
        for k,v in [('jurisdiction',jurisdiction),('source_id',source_id)]:
            if v: filters.append(k+'=%s'); params.append(v)
        conn.execute('DELETE FROM legal_assertion_current_group'+(' WHERE '+' AND '.join(filters) if filters else ''),params)
    current=0; counts=Counter(); inserted=0; total=0; relations=0
    for g in groups(data,texts):
        total+=1; is_current=(g['jurisdiction'],g['source_id'],g['source_checksum']) in texts
        current+=int(is_current)
        result=g['result']; relations+=len(result['relations'])
        for d in result['diagnostics']: counts.update(d['codes'])
        if execute:
            keys=list(g); vals=[canonical(g[k]) if k=='result' else g[k] for k in keys]
            inserted+=conn.execute('INSERT INTO legal_assertion_group ('+','.join(keys)+') VALUES ('+','.join('%s::jsonb' if k=='result' else '%s' for k in keys)+') ON CONFLICT(fingerprint) DO NOTHING',vals).rowcount
            if is_current: conn.execute('INSERT INTO legal_assertion_current_group VALUES (%s,%s,%s) ON CONFLICT DO NOTHING',(g['group_id'],g['jurisdiction'],g['source_id']))
            for uid in result['members']: conn.execute('INSERT INTO legal_assertion_group_member VALUES (%s,%s) ON CONFLICT DO NOTHING',(g['group_id'],uid))
            for r in result['relations']: conn.execute('INSERT INTO legal_assertion_relation VALUES (%s,%s,%s,%s::jsonb) ON CONFLICT DO NOTHING',(g['group_id'],r['a'],r['b'],canonical(r['relations'])))
    return dict(mode='execute' if execute else 'dry-run',assertions=len(data),groups=total,current_groups=current,relations=relations,inserted_groups=inserted,diagnostics=dict(counts),llm_calls=0)
