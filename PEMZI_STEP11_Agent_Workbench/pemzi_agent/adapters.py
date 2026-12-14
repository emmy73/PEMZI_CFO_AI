"""Trusted sibling modules; never import a path supplied by a model."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1]

def prior():
    for folder,module in [('PEMZI_STEP8_RAG_Workbench','pemzi_rag'),('PEMZI_STEP9_Tool_Workbench','pemzi_tools'),('PEMZI_STEP10_Memory_Workbench','pemzi_memory')]:
        for p in (ROOT,ROOT.parent,ROOT.parent/folder):
            if (p/module/'__init__.py').is_file() and str(p) not in sys.path:
                sys.path.insert(0,str(p))

def tool_engine(root):
    prior()
    from pemzi_tools.engine import Engine
    return Engine(root)

def memory_preview():
    prior()
    from pemzi_memory.core import MemoryStore,Scope
    # Fresh synthetic fixture, not the user's real memory database.
    with TemporaryDirectory() as d:
        s=MemoryStore(Path(d)/'memory.sqlite3'); scope=Scope('DEMO_A','CFO','ANALYST_A')
        for key,value in [('display_scale','millions'),('report_audience','board')]:
            mid=s.propose(scope,key,value,source='reviewed_demo'); s.decide(scope,mid,True)
        s.propose(scope,'reporting_currency','USD',source='model_candidate') # deliberately pending
        return s.recall(scope,'report currency scale audience')
