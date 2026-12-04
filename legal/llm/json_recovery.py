"""Recover a single complete JSON object, never repair invented values."""
import json
import re


def decode(raw):
    if not isinstance(raw, str) or len(raw)>2_000_000:
        raise ValueError('invalid response size')
    def unique(pairs):
        out={}
        for k,v in pairs:
            if k in out: raise ValueError('duplicate JSON key')
            out[k]=v
        return out
    def invalid_constant(value):
        raise ValueError('nonfinite JSON constant')
    decoder=json.JSONDecoder(object_pairs_hook=unique,parse_constant=invalid_constant)
    s=raw.strip().lstrip('\ufeff').strip()
    if s.startswith('{'):
        obj,end=decoder.raw_decode(s)
        if not s[end:].strip(): return obj,'direct'
    fences=re.findall(r'```(?:json)?\s*\n?(.*?)```',s,re.S|re.I)
    if fences:
        if len(fences)!=1: raise ValueError('ambiguous fenced response')
        obj,end=decoder.raw_decode(fences[0].strip())
        if fences[0].strip()[end:].strip() or not isinstance(obj,dict): raise ValueError('invalid fence')
        return obj,'fenced'
    start=s.find('{')
    if start<0 or '[' in s[:start]: raise ValueError('no object')
    obj,end=decoder.raw_decode(s,start)
    if '{' in s[end:] or '}' in s[end:] or '[' in s[end:] or ']' in s[end:]: raise ValueError('ambiguous response')
    return obj,'embedded'
