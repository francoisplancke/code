from decimal import Decimal
import pytest
from legal.obligations.remote_budget import Budget
from legal.llm.structured_transport import request_spec
from legal.llm.providers import LLMConfig

def test_budget():
    b=Budget(1,100,Decimal('1'),Decimal('1'),Decimal('2'))
    assert b.reserve(50,50)==(100,Decimal('0.00015'))
    assert b.reserve(1,1) is None

def test_budget_cost():
    b=Budget(2,100,Decimal('0'),Decimal('1'),Decimal('2'))
    assert b.reserve(1,1) is None and b.calls==0

@pytest.mark.parametrize('provider,url',[('deepseek','https://api.deepseek.com/v1'),('gemini','https://generativelanguage.googleapis.com/v1beta')])
def test_transport(provider,url):
    cfg=LLMConfig(provider,'model',url,'secret')
    endpoint,headers,payload=request_spec(cfg,[{'role':'system','content':'json'},{'role':'user','content':'source'}],768,{'type':'object'})
    assert 'secret' not in endpoint and 'secret' not in str(payload)
    assert endpoint.startswith(url)
    if provider=='gemini': assert headers['x-goog-api-key']=='secret' and payload['generationConfig']['maxOutputTokens']==768
    else: assert payload['max_tokens']==768 and payload['response_format']['type']=='json_object'

def test_reject_endpoint():
    with pytest.raises(ValueError): request_spec(LLMConfig('deepseek','m','https://evil.example','secret'),[],1,{})
