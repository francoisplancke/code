#!/usr/bin/env python3
"""Index stored obligations; no LLM and no mutation of source/extraction rows."""
from __future__ import annotations
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from legal.obligations.catalog import INDEX_VERSION, MAPPING_VERSION, actor_codes, flatten_json_list, search_document, source_parts

from legal.obligations.actor_ontology import record_dynamic, Ontology

SELECT = '''
SELECT o.obligation_id,o.jurisdiction,o.modality,o.review_status,o.confidence,
 o.actor,o.action,o.object,o.conditions,o.exceptions,o.source_checksum,
 o.eu_provision_id,o.legi_version_id,
 ep.label AS eu_label,ep.kind AS eu_kind,ea.title AS eu_title,ea.document_date AS eu_date,
 v.source_id AS fr_source_id,u.numero AS fr_numero,t.titre AS fr_title,t.type AS fr_kind,v.date_debut AS fr_date
FROM legal_obligation o
LEFT JOIN eu_provision ep ON ep.provision_id=o.eu_provision_id
LEFT JOIN eu_act ea ON ea.celex=ep.celex
LEFT JOIN version v ON v.id=o.legi_version_id
LEFT JOIN unite u ON u.id=v.unite_id
LEFT JOIN texte t ON t.id=u.texte_id
WHERE o.obligation_id::text > %s
ORDER BY o.obligation_id::text LIMIT %s
'''
UPSERT = '''
INSERT INTO legal_obligation_search
(obligation_id,jurisdiction,modality,review_status,confidence,actor_original,action,object,
 conditions_text,exceptions_text,source_id,source_label,source_title,source_kind,source_date,
 source_checksum,search_text,index_version)
VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
ON CONFLICT(obligation_id) DO UPDATE SET
 jurisdiction=EXCLUDED.jurisdiction, modality=EXCLUDED.modality,
 review_status=EXCLUDED.review_status, confidence=EXCLUDED.confidence,
 actor_original=EXCLUDED.actor_original,action=EXCLUDED.action,object=EXCLUDED.object,
 conditions_text=EXCLUDED.conditions_text,exceptions_text=EXCLUDED.exceptions_text,
 source_id=EXCLUDED.source_id,source_label=EXCLUDED.source_label,
 source_title=EXCLUDED.source_title,source_kind=EXCLUDED.source_kind,
 source_date=EXCLUDED.source_date,source_checksum=EXCLUDED.source_checksum,
 search_text=EXCLUDED.search_text,index_version=EXCLUDED.index_version,indexed_at=now()
WHERE (legal_obligation_search.jurisdiction,legal_obligation_search.modality,
 legal_obligation_search.review_status,legal_obligation_search.confidence,
 legal_obligation_search.actor_original,legal_obligation_search.action,
 legal_obligation_search.object,legal_obligation_search.conditions_text,
 legal_obligation_search.exceptions_text,legal_obligation_search.source_id,
 legal_obligation_search.source_label,legal_obligation_search.source_title,
 legal_obligation_search.source_kind,legal_obligation_search.source_date,
 legal_obligation_search.source_checksum,legal_obligation_search.search_text,
 legal_obligation_search.index_version) IS DISTINCT FROM
 (EXCLUDED.jurisdiction,EXCLUDED.modality,EXCLUDED.review_status,EXCLUDED.confidence,
 EXCLUDED.actor_original,EXCLUDED.action,EXCLUDED.object,EXCLUDED.conditions_text,
 EXCLUDED.exceptions_text,EXCLUDED.source_id,EXCLUDED.source_label,
 EXCLUDED.source_title,EXCLUDED.source_kind,EXCLUDED.source_date,
 EXCLUDED.source_checksum,EXCLUDED.search_text,EXCLUDED.index_version)
'''

def index_batch(conn, last: str, batch_size: int) -> tuple[str, int]:
    from psycopg.rows import dict_row
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(SELECT, (last, batch_size))
        rows = cur.fetchall()
    ontology = Ontology.load(conn)
    for row in rows:
        source_id, label, title, kind, date = source_parts(row)
        params = (row['obligation_id'],row['jurisdiction'],row['modality'],row['review_status'],row['confidence'],
                  row['actor'],row['action'],row['object'],flatten_json_list(row['conditions']),
                  flatten_json_list(row['exceptions']),source_id,label,title,kind,date,row['source_checksum'],
                  search_document(row['actor'],row['modality'],row['action'],row['object'],row['conditions'],row['exceptions']),INDEX_VERSION)
        conn.execute(UPSERT, params)
        # Preserve manual actor mappings; only rebuild RULE mappings.
        conn.execute("DELETE FROM legal_obligation_actor WHERE obligation_id=%s AND method='RULE'",(row['obligation_id'],))
        result = record_dynamic(conn, row, ontology)
        for code in ([result.actor_code] if result.actor_code else []):
            conn.execute('''INSERT INTO legal_obligation_actor(obligation_id,actor_code,method,mapping_version)
                VALUES (%s,%s,'RULE',%s) ON CONFLICT (obligation_id,actor_code) DO NOTHING''',
                (row['obligation_id'],code,ontology.version))
    return (str(rows[-1]['obligation_id']) if rows else last),len(rows)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--batch-size',type=int,default=250)
    args=p.parse_args(argv)
    if not 1 <= args.batch_size <= 5000: p.error('batch-size must be 1..5000')
    dsn=os.environ.get('LEGAL_DSN') or os.environ.get('DATABASE_DSN')
    if not dsn: p.error('LEGAL_DSN or DATABASE_DSN is required')
    import psycopg
    total=0;last=''
    with psycopg.connect(dsn) as conn:
        while True:
            with conn.transaction():
                last,count=index_batch(conn,last,args.batch_size)
            total+=count
            print(f'indexed={total} last={last}',flush=True)
            if count < args.batch_size: break
    return 0
if __name__=='__main__': raise SystemExit(main())
