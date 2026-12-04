"""Normalize provider counters without inventing missing usage or prices."""
def usage(a):
    m=a.get('metadata') or {}; u=m.get('usage') or {}; p=a['input'].get('provider','local')
    def count(k):
        v=u.get(k); return v if type(v) is int and v>=0 else None
    gem=p=='gemini'
    return dict(provider=p,requested_model=a['input'].get('model'),resolved_model=m.get('model'),input_tokens=count('promptTokenCount' if gem else 'prompt_tokens'),output_tokens=count('candidatesTokenCount' if gem else 'completion_tokens'),total_tokens=count('totalTokenCount' if gem else 'total_tokens'),cached_tokens=count('cachedContentTokenCount' if gem else 'prompt_cache_hit_tokens'),thinking_tokens=count('thoughtsTokenCount'),reserved_cost=(a.get('budget') or {}).get('reserved_cost'))
