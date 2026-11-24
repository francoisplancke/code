#!/usr/bin/env python3
"""R7.5.1 auditable extraction campaign with conservative coverage accounting.

Long texts are marked PROCESSED_PARTIAL (0 chars) and NOT extracted; they require
an offset-safe segmentation/storage extension. No source is silently truncated.
"""
from __future__ import annotations
import argparse
import json
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from legal.obligations.campaign import (MAX_SOURCE_CHARS, classify_result,
                                       existing_status, record, select_sources)
from legal.obligations.cascade import CreditExhausted, process_source


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--jurisdiction',choices=('EU','FR'),required=True)
    p.add_argument('--limit',type=int,default=50)
    p.add_argument('--dry-run',action='store_true')
    p.add_argument('--retry-failed',action='store_true')
    p.add_argument('--index-after',action='store_true',help='Rebuild R7.5.0 search index after successful campaign')
    args=p.parse_args(argv)
    if not 1 <= args.limit <= 10000: p.error('--limit must be 1..10000')
    dsn=os.environ.get('LEGAL_DSN') or os.environ.get('DATABASE_DSN')
    if not dsn: p.error('LEGAL_DSN or DATABASE_DSN required')
    import psycopg
    counters={}
    with psycopg.connect(dsn,autocommit=True) as conn:
        sources=select_sources(conn,args.jurisdiction,limit=args.limit,retry_failed=args.retry_failed)
        for source in sources:
            status=existing_status(conn,source)
            if len(source.text)>MAX_SOURCE_CHARS:
                result={'status':'LONG_SOURCE_DEFERRED','length':len(source.text)}
                if not args.dry_run:
                    record(conn,source,'PROCESSED_PARTIAL',0,details={'reason':'LONG_SOURCE_NOT_SEGMENTED','max_chars':MAX_SOURCE_CHARS})
            elif status in ('COMPLETED','NEEDS_REVIEW'):
                result={'status':status,'reconciled':True}
                if not args.dry_run:
                    record(conn,source,'PROCESSED_FULL',len(source.text),cascade_status=status)
            elif status in ('FAILED','CREDIT_EXHAUSTED') and not args.retry_failed:
                result={'status':'FAILED_PREVIOUSLY','cascade_status':status}
                if not args.dry_run:
                    record(conn,source,'FAILED',0,cascade_status=status)
            elif args.dry_run:
                result={'status':'WOULD_EXTRACT','length':len(source.text)}
            else:
                try:
                    result=process_source(conn,jurisdiction=source.jurisdiction,
                        source_id=source.source_id,source_text=source.text,
                        retry_failed=args.retry_failed)
                    if result['status']=='SKIPPED':
                        persisted=existing_status(conn,source)
                        if persisted not in ('COMPLETED','NEEDS_REVIEW'):
                            raise RuntimeError(f'cannot reconcile SKIPPED source: {persisted}')
                        result={'status':persisted,'reconciled':True}
                    processing,processed_chars=classify_result(result,len(source.text))
                    record(conn,source,processing,processed_chars,cascade_status=result['status'])
                except CreditExhausted:
                    record(conn,source,'FAILED',0,cascade_status='CREDIT_EXHAUSTED')
                    print(json.dumps({'source_id':source.source_id,'status':'CREDIT_EXHAUSTED'}),flush=True)
                    return 42
                except Exception as exc:
                    record(conn,source,'FAILED',0,details={'error_type':type(exc).__name__})
                    print(f'ERROR source={source.source_id} {type(exc).__name__}: {exc}',file=sys.stderr,flush=True)
                    return 1
            counters[result['status']]=counters.get(result['status'],0)+1
            print(json.dumps({'source_id':source.source_id,**result},ensure_ascii=False,default=str),flush=True)
    print(json.dumps({'summary':counters},ensure_ascii=False),flush=True)
    if args.index_after and not args.dry_run:
        from scripts.index_obligations import main as index_main
        return index_main([])
    return 0

if __name__=='__main__': raise SystemExit(main())
