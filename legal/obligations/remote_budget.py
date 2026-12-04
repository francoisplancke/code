from decimal import Decimal
from dataclasses import dataclass

@dataclass
class Budget:
    max_calls:int
    max_tokens:int
    max_cost:Decimal
    input_rate:Decimal
    output_rate:Decimal
    calls:int=0
    tokens:int=0
    cost:Decimal=Decimal(0)
    def __post_init__(self):
        if self.max_calls<=0 or self.max_tokens<=0 or any(not x.is_finite() or x<0 for x in (self.max_cost,self.input_rate,self.output_rate)): raise ValueError('invalid budget')
    def reserve(self, input_tokens, output_tokens):
        if input_tokens<0 or output_tokens<=0: raise ValueError('invalid tokens')
        n=input_tokens+output_tokens; cost=(input_tokens*self.input_rate+output_tokens*self.output_rate)/Decimal(1000000)
        if self.calls+1>self.max_calls or self.tokens+n>self.max_tokens or self.cost+cost>self.max_cost: return None
        self.calls+=1; self.tokens+=n; self.cost+=cost
        return n,cost
