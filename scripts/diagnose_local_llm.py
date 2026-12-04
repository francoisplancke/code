#!/usr/bin/env python3
import json
from legal.llm.providers import _provider_config
from legal.llm.context_budget import probe
if __name__=='__main__':
    try: print(json.dumps(probe(_provider_config('local'),[{'role':'user','content':'Réponds OK.'}])))
    except (OSError,ValueError,KeyError,TypeError) as e: print(json.dumps({'status':'UNAVAILABLE','error_type':type(e).__name__})); raise SystemExit(1)
