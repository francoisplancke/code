"""Portable extraction observations. Strict merge, never invokes providers."""
import hashlib
import json
import zipfile
from pathlib import Path
from .extract import checksum

TABLES = {
    'legal_obligation_run': ('run_id',),
    'legal_obligation': ('obligation_id',),
    'legal_extraction_attempt': ('attempt_id',),
    'legal_extraction_cascade': ('jurisdiction','source_id','source_checksum','policy_version'),
    'legal_source_completeness': ('jurisdiction','source_id','source_checksum','extraction_policy_version'),
}
FORMAT = 'r761-knowledge-v1'


def digest(data): return hashlib.sha256(data).hexdigest()


def export_bundle(conn, path, jurisdiction=None, source_ids=()):
    if source_ids and not jurisdiction: raise ValueError('source ids require jurisdiction')
    if jurisdiction not in (None,'EU','FR'): raise ValueError('invalid jurisdiction')
    path=Path(path)
    # A consistent snapshot; reject live observations rather than exporting orphan work.
    with conn.transaction():
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        conn.execute("SET LOCAL TIME ZONE 'UTC'")
        data={}
        for table in TABLES:
            if table=='legal_obligation_run':
                j="parameters->>'source_jurisdiction'"; s="parameters->>'source_id'"
            elif table=='legal_obligation':
                j='jurisdiction'; s='COALESCE(eu_provision_id,legi_version_id::text)'
            else: j='jurisdiction'; s='source_id'
            where=[]; params=[]
            if jurisdiction: where.append(j+'=%s'); params.append(jurisdiction)
            if source_ids: where.append(s+'=ANY(%s)'); params.append(list(source_ids))
            if table in ('legal_extraction_attempt','legal_extraction_cascade','legal_obligation_run'):
                active=where+["status IN ('RUNNING','RECEIVED')"]
                if conn.execute(f"SELECT 1 FROM {table} WHERE "+" AND ".join(active)+" LIMIT 1",params).fetchone():
                    raise ValueError("active or interrupted work: "+table)
            sql=f'SELECT to_jsonb(t)::text FROM {table} t'+(' WHERE '+' AND '.join(where) if where else '')
            rows=conn.execute(sql,params).fetchall()
            data[table+'.jsonl']=('\n'.join(r[0] for r in rows)+'\n' if rows else '').encode()
    manifest={'format':FORMAT,'files':{name:{'sha256':digest(raw),'rows':len(raw.splitlines())} for name,raw in data.items()}}
    # Exclusive creation: never overwrite an existing backup.
    with zipfile.ZipFile(path,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for name,raw in data.items(): z.writestr(name,raw)
        z.writestr('manifest.json',json.dumps(manifest,sort_keys=True))
    return manifest


def read_bundle(path):
    with zipfile.ZipFile(path) as z:
        expected={'manifest.json',*(t+'.jsonl' for t in TABLES)}
        if set(z.namelist())!=expected or len(z.namelist())!=len(expected): raise ValueError('unexpected bundle entries')
        manifest=json.loads(z.read('manifest.json'))
        if manifest['format']!=FORMAT or set(manifest['files'])!=expected-{'manifest.json'}: raise ValueError('unsupported manifest')
        result={}
        for table in TABLES:
            name=table+'.jsonl'; raw=z.read(name); meta=manifest['files'][name]
            if digest(raw)!=meta['sha256'] or len(raw.splitlines())!=meta['rows']: raise ValueError('bundle checksum/count mismatch: '+name)
            result[table]=[line.decode() for line in raw.splitlines()]
        return result


def import_bundle(conn,path,execute=False):
    data=read_bundle(path); counts={}; checked=set()
    with conn.transaction(force_rollback=not execute):
        conn.execute("SET LOCAL TIME ZONE 'UTC'")
        # Serialize merge against writers, with fixed lock order. No network calls.
        for table in TABLES: conn.execute(f'LOCK TABLE {table} IN SHARE ROW EXCLUSIVE MODE')
        for table,keys in TABLES.items():
            counts[table]={'inserted':0,'existing':0}
            rows=data[table]
            if table=='legal_extraction_attempt':
                # Parent attempts precede retries (timestamps are not sufficient).
                pending={json.loads(x)['attempt_id']:x for x in rows}; rows=[]
                if len(pending)!=len(data[table]): raise ValueError('duplicate attempt id')
                while pending:
                    ready=[k for k,v in pending.items() if json.loads(v).get('retry_of') not in pending]
                    if not ready: raise ValueError('cyclic retry lineage')
                    for k in ready: rows.append(pending.pop(k))
            for raw in rows:
                row=json.loads(raw)
                if table!='legal_obligation_run':
                    j=row['jurisdiction']; s=row.get('source_id') or row.get('eu_provision_id') or row.get('legi_version_id'); d=row['source_checksum']
                    if j not in ('EU','FR'): raise ValueError('invalid jurisdiction')
                    if (j,s,d) not in checked:
                        t,i,c=('eu_provision','provision_id','text') if j=='EU' else ('version','id','contenu')
                        source=conn.execute(f'SELECT {c} FROM {t} WHERE {i}=%s FOR SHARE',(s,)).fetchone()
                        if not source or source[0] is None or checksum(source[0])!=d: raise ValueError(f'source missing or changed: {j}/{s}')
                        checked.add((j,s,d))
                # Reject schema drift instead of silently dropping fields.
                normalized=conn.execute(f'SELECT to_jsonb(x) = %s::jsonb FROM jsonb_populate_record(NULL::{table},%s::jsonb) x',(raw,raw)).fetchone()[0]
                if not normalized: raise ValueError('schema mismatch: '+table)
                where=' AND '.join(k+'=%s' for k in keys); args=[row[k] for k in keys]
                existing=conn.execute(f'SELECT to_jsonb(t)=%s::jsonb FROM {table} t WHERE {where}',[raw,*args]).fetchone()
                if existing:
                    if not existing[0]: raise ValueError(f'conflicting existing row: {table}/{args}')
                    counts[table]['existing']+=1
                else:
                    conn.execute(f'INSERT INTO {table} SELECT * FROM jsonb_populate_record(NULL::{table},%s::jsonb)',(raw,))
                    counts[table]['inserted']+=1
    return counts
