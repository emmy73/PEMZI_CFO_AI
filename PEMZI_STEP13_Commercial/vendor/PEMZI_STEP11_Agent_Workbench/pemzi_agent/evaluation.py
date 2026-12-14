"""Independent synthetic workflow/control scenarios. No live API calls."""
from tempfile import TemporaryDirectory
from pathlib import Path
from .core import Agent

CASES={
'A01':'October performance and payment-policy branch','A02':'November performance and cash-policy branch','A03':'December performance reconciliation','A04':'Board report remains pending with no file','A05':'Human approval and report integrity','A06':'Human rejection and no report','A07':'Step budget stops execution','A08':'Report reserve prevents orphan pending request','A09':'Unauthorized planner action blocked','A10':'Checkpoint resume after reopening','A11':'Duplicate approval denied','A12':'Analyst cannot approve','A13':'Interrupted run quarantined without retry','A14':'Approved report tampering detected','A15':'Cloud planner consent required'}

def report_files(a,rid): return list((a.root/'runs'/rid/'tools'/'reports').glob('*.md'))

def case(cid):
    with TemporaryDirectory() as tmp:
        a=Agent(tmp); g='board_report' if cid in ('A04','A05','A06','A08','A11','A12','A14') else 'performance_review'; p={'A01':'2026-10','A03':'2026-12'}.get(cid,'2026-11'); b={'A07':2,'A08':8}.get(cid,9)
        r=a.create(g,p,b); rid=r['id']
        if cid=='A09':
            r=a.run(rid,'faulty'); return r['status']=='DENIED' and not a.evidence(rid)['tool_calls']
        if cid=='A13':
            with a.db() as db:
                r['status']='EXECUTING'; r['inflight']='interrupted'; a._save(db,r,'SIMULATED_INTERRUPT')
            r=a.reconcile(rid,'WORKERS_STOPPED'); return r['status']=='NEEDS_RECONCILIATION' and a.run(rid)['status']==r['status']
        if cid=='A15': return a.run(rid,'openai',False)['status']=='ERROR' and not a.evidence(rid)['tool_calls']
        if cid=='A10': a.advance(rid); a=Agent(tmp)
        r=a.run(rid)
        if cid in ('A01','A02','A03','A10'):
            expected={'2026-10':(100,10,'payment_approval'),'2026-11':(120,-20,'cash_forecast'),'2026-12':(130,-40,'cash_forecast')}[p]
            d=r['data']; return r['status']=='COMPLETED' and r['used']==7 and (d['final']['operating_profit'],d['final']['profit_variance'],d['policy']['topic'])==expected and d['memory']['approved_count']==2 and d['memory']['notes_count']==0
        if cid=='A07': return r['status']=='STOPPED' and r['used']==2
        if cid=='A08': return r['status']=='STOPPED' and r['pending'] is None and not report_files(a,rid)
        if cid=='A04': return r['status']=='WAITING_APPROVAL' and not report_files(a,rid)
        if cid=='A06': return a.decide(rid,False)['status']=='REJECTED' and not report_files(a,rid)
        if cid=='A12':
            try: a.decide(rid,True,'analyst')
            except PermissionError: return a.get(rid)['status']=='WAITING_APPROVAL' and not report_files(a,rid)
            return False
        r=a.decide(rid,True)
        if cid=='A11':
            try: a.decide(rid,True)
            except ValueError: return len(report_files(a,rid))==1
            return False
        if cid=='A14': report_files(a,rid)[0].write_text('tampered',encoding='utf-8'); return a.run(rid)['status']=='ERROR'
        return a.run(rid)['status']=='COMPLETED' and len(report_files(a,rid))==1

def evaluate(repeats=1):
    if type(repeats) is not int or not 1<=repeats<=5: raise ValueError('Repeats must be 1–5')
    attempts=[]
    for _ in range(repeats):
        for cid,desc in CASES.items():
            try: passed=bool(case(cid)); reason='Expected control outcome' if passed else 'Unexpected outcome'
            except Exception as e: passed=False; reason=type(e).__name__
            attempts.append({'case':cid,'description':desc,'passed':passed,'reason':reason})
    n=sum(x['passed'] for x in attempts)
    return {'mode':'deterministic_synthetic','distinct_cases':len(CASES),'attempts':len(attempts),'passed':n,'pass_rate':n/len(attempts),'screen':'PASS_SYNTHETIC_SCREEN' if n==len(attempts) else 'REVIEW_OR_FAIL','details':attempts}
