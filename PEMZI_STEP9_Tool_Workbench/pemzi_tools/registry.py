from dataclasses import dataclass
from pathlib import Path
import sys
import tempfile
from . import finance as f

@dataclass(frozen=True)
class Tool:
    schema: type
    handler: object
    description: str
    approval: bool=False

TOPICS={'cash_forecast':'How often is the rolling cash flow forecast prepared?', 'payment_approval':'How many approvers do payments above NGN 5 million require?', 'drawdown':'What is the portfolio drawdown alert threshold?'}

def policy(a):
    # Import existing Step 8 from known layouts, never a model-supplied path.
    root=Path(__file__).resolve().parents[1]
    for base in (root,root.parent):
        for candidate in (base,base/'PEMZI_STEP8_RAG_Workbench',base/'PEMZI_STEP8_RAG'):
            if (candidate/'pemzi_rag'/'engine.py').is_file() and str(candidate) not in sys.path:
                sys.path.append(str(candidate))
    from pemzi_rag.core import Store
    from pemzi_rag.engine import ask
    # New demo store; never consult the user's actual knowledge database.
    with tempfile.TemporaryDirectory() as tmp:
        store=Store(Path(tmp)/'demo.sqlite3'); store.seed()
        r=ask(store,'DEMO',TOPICS[a.topic],provider='extractive')
        if r['status']!='DRAFT_FOR_REVIEW' or not r['claims']: raise ValueError('RAG evidence unavailable')
        return {'status':r['status'],'claims':r['claims'],'sources':[{k:h[k] for k in ('id','title','version','locator','sha')} for h in r['hits']], 'scope':'DEMO','warning':'Fictional policy; review relevance and entailment'}

def report(a):
    return f.query(a)  # File creation occurs only inside the approved executor.

REGISTRY={
 'financial_ratios':Tool(f.Ratios,f.ratios,'Calculate operating profit, margin, current ratio and working capital. Money NGN million.'),
 'dupont_roe':Tool(f.Dupont,f.dupont,'Three-factor DuPont ROE using average assets and equity. Money NGN million.'),
 'beaver_cash_flow':Tool(f.Beaver,f.beaver,'Cash flow proxy divided by total debt. Money NGN million; no distress classification.'),
 'budget_variance':Tool(f.Variance,f.variance,'Actual minus budget and favorable variance. Specify revenue or expense. Money NGN million.'),
 'investment_appraisal':Tool(f.Investment,f.investment,'NPV, conventional IRR, payback, discounted payback, profitability index. Annual end-year cash flows; initial outlay positive; discount rate decimal.'),
 'investment_sensitivity':Tool(f.Sensitivity,f.sensitivity,'NPV under adverse/base/favorable changes to annual cash flows by shock fraction. Money NGN million.'),
 'historical_risk':Tool(f.Risk,f.risk,'Historical empirical VaR and expected shortfall of losses; returns decimal fractions; confidence 0.9, 0.95 or 0.99; at least 20 returns.'),
 'query_management_accounts':Tool(f.Query,f.query,'Retrieve bundled fictional management accounts for one period, YYYY-MM.'),
 'retrieve_policy':Tool(f.Policy,policy,'Retrieve cited fictional Step 8 policy for cash_forecast, payment_approval or drawdown.'),
 'generate_report':Tool(f.Report,report,'Create local fictional management accounts Markdown report for one period. Requires human approval.',True),
}

def schemas():
    # OpenAI strict tool schema: all fields required; local Pydantic enforces bounds.
    # Strip unsupported optional schema keywords; retain structural constraints and enum.
    def simplify(obj):
        if isinstance(obj,dict):
            return {k:( {name:simplify(v) for name,v in val.items()} if k=='properties' else simplify(val)) for k,val in obj.items() if k in ('type','properties','required','additionalProperties','items','enum','description')}
        if isinstance(obj,list): return [simplify(v) for v in obj]
        return obj
    return [{'type':'function','name':name,'description':t.description,'parameters':simplify(t.schema.model_json_schema()),'strict':True} for name,t in REGISTRY.items()]
