"""Pure deterministic functions. Money: NGN million; rates: decimal fractions."""
import math
import sqlite3
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field

class Args(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, allow_inf_nan=False)

Money = Annotated[float, Field(ge=-1e12, le=1e12)]
NonNeg = Annotated[float, Field(ge=0, le=1e12)]
Positive = Annotated[float, Field(gt=0, le=1e12)]
Rate = Annotated[float, Field(ge=0, le=1)]
class Ratios(Args):
    revenue: NonNeg
    operating_cost: NonNeg
    current_assets: NonNeg
    current_liabilities: NonNeg
class Dupont(Args):
    revenue: Positive
    net_income: Money
    average_assets: Positive
    average_equity: Positive
class Beaver(Args):
    cash_flow_proxy: Money
    total_debt: NonNeg
class Variance(Args):
    actual: NonNeg
    budget: NonNeg
    kind: Literal['revenue','expense']
class Investment(Args):
    initial_outlay: Positive
    annual_cash_flows: Annotated[list[Money], Field(min_length=1,max_length=30)]
    discount_rate: Rate
class Risk(Args):
    returns: Annotated[list[Annotated[float, Field(ge=-1,le=10)]], Field(min_length=20,max_length=1000)]
    confidence: Literal[0.9,0.95,0.99]
class Sensitivity(Investment):
    shock: Rate
class Query(Args):
    period: Literal['2026-10','2026-11','2026-12']
class Policy(Args):
    topic: Literal['cash_forecast','payment_approval','drawdown']
class Report(Query):
    pass

def ratios(a):
    p=a.revenue-a.operating_cost
    return dict(operating_profit=p, operating_margin=p/a.revenue if a.revenue else None,current_ratio=a.current_assets/a.current_liabilities if a.current_liabilities else None,working_capital=a.current_assets-a.current_liabilities,unit='NGN million; ratios decimal')
def dupont(a):
    m=a.net_income/a.revenue; t=a.revenue/a.average_assets; e=a.average_assets/a.average_equity
    return dict(net_margin=m,asset_turnover=t,equity_multiplier=e,roe=m*t*e,unit='decimal ratios')
def beaver(a):
    return dict(cash_flow_to_debt=a.cash_flow_proxy/a.total_debt if a.total_debt else None,definition='User-supplied cash flow proxy divided by total debt; no distress classification')
def variance(a):
    v=a.actual-a.budget; f=v if a.kind=='revenue' else -v
    return dict(actual_minus_budget=v,favorable_variance=f,variance_pct=v/a.budget if a.budget else None,classification='favorable' if f>0 else 'unfavorable' if f<0 else 'on_budget',unit='NGN million; variance_pct decimal')
def npv(rate,flows):
    return sum(v/(1+rate)**i for i,v in enumerate(flows))
def investment(a):
    flows=[-a.initial_outlay,*a.annual_cash_flows]; r=a.discount_rate
    # Only conventional cash flows: monotonic NPV; other patterns deliberately abstain.
    irr=None
    if all(v>=0 for v in flows[1:]) and any(v>0 for v in flows[1:]):
        lo,hi=-.999999,1.0
        while npv(hi,flows)>0 and hi<1e6: hi*=2
        if npv(lo,flows)>=0 and npv(hi,flows)<=0:
            for _ in range(100):
                mid=(lo+hi)/2
                if npv(mid,flows)>0: lo=mid
                else: hi=mid
            irr=(lo+hi)/2
    def payback(discount):
        # First crossing, assumes uniform accrual within each year; no claim of sustained recovery.
        cum=flows[0]
        for i,v in enumerate(flows[1:],1):
            v=v/(1+discount)**i
            if cum<0 and cum+v>=0 and v>0: return i-1-cum/v
            cum+=v
        return None
    return dict(npv=npv(r,flows),irr=irr,payback_years=payback(0),discounted_payback_years=payback(r),profitability_index=(npv(r,flows)+a.initial_outlay)/a.initial_outlay,irr_status='unique_conventional' if irr is not None else 'not_reported',unit='NGN million; rates decimal; years')
def sensitivity(a):
    return {label:npv(a.discount_rate,[-a.initial_outlay,*[v+(sign*a.shock*abs(v)) for v in a.annual_cash_flows]]) for label,sign in [('downside',-1),('base',0),('upside',1)]}
def risk(a):
    # Empirical upper tail of losses; fractional boundary for exact tail mass.
    losses=sorted((-r for r in a.returns),reverse=True); n=len(losses)
    mass=round((1-a.confidence)*n,12); count=math.floor(mass); fraction=mass-count
    es=(sum(losses[:count])+(fraction*losses[count] if fraction else 0))/mass
    # Inverse empirical CDF: ceil(confidence*n), ascending order.
    var=sorted(losses)[math.ceil(a.confidence*n)-1]
    return dict(var=var,expected_shortfall=es,confidence=a.confidence,observations=n,tail_mass=mass,warning='Thin historical tail; not a forecast' if mass<10 else 'Historical sample only',unit='decimal loss; negative means gain')
DATA=[('2026-10',500.,400.,480.,390.),('2026-11',540.,420.,550.,410.),('2026-12',580.,450.,600.,430.)]
def query(a):
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE demo(period TEXT, revenue REAL, expense REAL, budget_revenue REAL, budget_expense REAL)')
        db.executemany('INSERT INTO demo VALUES(?,?,?,?,?)',DATA)
        db.execute('PRAGMA query_only=ON')
        row=db.execute('SELECT period,revenue,expense,budget_revenue,budget_expense FROM demo WHERE period=?',(a.period,)).fetchone()
    return dict(zip(('period','revenue','expense','budget_revenue','budget_expense'),row)) | {'unit':'NGN million','source':'Bundled fictional management accounts'}
