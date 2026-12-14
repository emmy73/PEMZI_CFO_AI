"""Explicit read-only demo integration. Memory never changes a tool argument or role."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from .core import MemoryStore, Scope, role_is

ROOT = Path(__file__).resolve().parents[1]

def locate_prior_packages():
    # Trusted project layout only, never a user/model supplied module path.
    for base in (ROOT, ROOT.parent):
        for folder,module in [('PEMZI_STEP8_RAG_Workbench','pemzi_rag'),('PEMZI_STEP8_RAG','pemzi_rag'),('PEMZI_STEP9_Tool_Workbench','pemzi_tools'),('PEMZI_STEP9_Tools','pemzi_tools')]:
            for p in (base,base/folder):
                if (p/module/'__init__.py').is_file() and str(p) not in sys.path: sys.path.append(str(p))

TOPICS = {'cash_forecast':'How often is the rolling cash flow forecast prepared?', 'payment_approval':'How many approvers do payments above NGN 5 million require?', 'drawdown':'What is the portfolio drawdown alert threshold?'}
PERIODS = ('2026-10','2026-11','2026-12')

def demo_context(store: MemoryStore, scope: Scope, period: str, topic: str, role='owner'):
    role_is(role,'owner')
    if period not in PERIODS or topic not in TOPICS: raise ValueError('Select a bundled fictional period and policy topic')
    locate_prior_packages()
    from pemzi_rag.core import Store
    from pemzi_rag.engine import ask
    from pemzi_tools.engine import Engine
    # Independent temporary DBs, no private Step 8 or Step 9 records, no write tools.
    bundle=store.recall(scope,'report presentation currency scale accounts audience fiscal year retrieval model task')
    with TemporaryDirectory() as tmp:
        kb=Store(Path(tmp)/'demo.sqlite3'); kb.seed()
        policy=ask(kb,'DEMO',TOPICS[topic],provider='extractive',hybrid=False,cloud_allowed=False)
        if policy['status']!='DRAFT_FOR_REVIEW': raise RuntimeError('Expected fictional policy evidence unavailable')
        e=Engine(Path(tmp)/'tools')
        call=e.submit('query_management_accounts',{'period':period},actor='analyst',origin='manual')
        if call['status']!='EXECUTED': raise RuntimeError('Expected fictional accounts unavailable')
        return {'status':'DRAFT_FOR_REVIEW','synthetic_only':True,'memory':bundle,'accounts':call['result'],
                'tool_request_id':call['id'],'policy_claims':policy['claims'],'policy_sources':[{k:h[k] for k in ('id','title','version','locator','sha')} for h in policy['hits']],
                'warning':'Memory is contextual only. Accounts remain NGN million; no currency conversion, provider routing, authorization or approval follows from a preference.'}
