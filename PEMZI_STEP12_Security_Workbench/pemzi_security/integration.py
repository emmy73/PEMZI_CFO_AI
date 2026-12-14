"""Trusted sibling source modules; synthetic-only, offline, transient scratch."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib, sys
ROOT=Path(__file__).resolve().parents[1]

def prior():
    # Only trusted installation directory, never user/model-provided module paths.
    p=ROOT.parent/'PEMZI_STEP11_Agent_Workbench'
    if not (p/'pemzi_agent'/'__init__.py').is_file(): raise RuntimeError('STEP 11 sibling installation missing')
    if str(p) not in sys.path: sys.path.insert(0,str(p))
    from pemzi_agent.adapters import prior as previous
    previous()
    import pemzi_rag,pemzi_tools,pemzi_memory,pemzi_agent
    return pemzi_agent

def run_synthetic(goal,period):
    prior()
    from pemzi_agent.core import Agent
    if goal not in ('performance_review','board_report') or period not in ('2026-10','2026-11','2026-12'): raise ValueError('Unsupported objective')
    with TemporaryDirectory(prefix='pemzi12-synthetic-') as scratch:
        a=Agent(scratch); r=a.create(goal,period,max_steps=9); rid=r['id']
        r=a.run(rid,planner='rules',cloud_allowed=False)
        if goal=='board_report':
            if r['status']!='WAITING_APPROVAL': raise RuntimeError('Expected internal approval gate')
            # Only invoked from the authenticated gateway after human approval.
            a.decide(rid,approve=True,role='reviewer'); r=a.run(rid,planner='rules',cloud_allowed=False)
        if r['status']!='COMPLETED': raise RuntimeError('Prior agent did not complete')
        d=r['data']; final=d['final']; f={k:final[k] for k in ('operating_profit','operating_margin','budget_operating_profit','profit_variance','unit')}
        result={'financials':f,'accounts':d['accounts']['result'],'policy':d['policy'],'memory':d['memory'],'agent_steps':r['used'],'status':'DRAFT_FOR_REVIEW','review_required':True,'synthetic_only':True,'limitations':final['limitations']}
        if goal=='board_report':
            rec=d['report']['result']; rel=rec['report']; expected=f"reports/{d['report']['id']}.md"
            if rel!=expected: raise RuntimeError('Unexpected report path')
            root=Path(scratch)/'runs'/rid/'tools'; path=root/rel
            if path.is_symlink() or path.resolve().parent!=(root/'reports').resolve() or path.stat().st_size>100000: raise RuntimeError('Unexpected report file')
            raw=path.read_bytes(); sha=hashlib.sha256(raw).hexdigest()
            if sha!=rec['sha256']: raise RuntimeError('Report integrity mismatch')
            result['report']={'markdown':raw.decode('utf-8'),'sha256':sha}
        return result
