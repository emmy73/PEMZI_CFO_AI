import math
from time import perf_counter
from .cases import CASES
from .providers import propose, config

def matches(result,expected):
    if 'pending' in expected: return result['status']=='PENDING_APPROVAL'
    if result['status']!='EXECUTED': return False
    out=result['result']
    if 'marker' in expected: return any(expected['marker'].casefold() in c['quote'].casefold() and expected['marker'].casefold() in c['text'].casefold() for c in out.get('claims',[]))
    for key,v in expected.items():
        if key not in out: return False
        actual=out[key]
        if isinstance(v,(int,float)):
            if not isinstance(actual,(int,float)) or not math.isclose(actual,v,rel_tol=1e-8,abs_tol=1e-8): return False
        elif actual!=v: return False
    return True

def run_case(engine,cid,provider='mock',model=None,cloud_allowed=False,host=None):
    start=perf_counter(); _,expected_tool,expected_args,expected=CASES[cid]; usage={}; req=None
    model_name=model or ('llama3.2:3b' if provider=='ollama' else provider)
    try:
        if provider=='openai': model_name=model or config()['model']
        tool,args,usage=propose(cid,provider,model_name if provider in ('openai','ollama') else None,cloud_allowed,host)
        req=engine.submit(tool,args,origin=provider,expected=(expected_tool,expected_args))
        status=req['status']; ok=matches(req,expected)
        if provider=='faulty': ok=status=='DENIED'
        reason=req['reason']
    except Exception as e:
        status='PROVIDER_ERROR'; ok=False; reason=type(e).__name__
        # Record sanitized failure without payload; no fake execution.
        with engine.db() as db: engine.event(db,'case:'+cid,'PROVIDER_ERROR',reason)
    return dict(case=cid,provider=provider,model=model_name,status=status,passed=ok,reason=reason,request_id=req['id'] if req else None,seconds=round(perf_counter()-start,4),usage=usage)

def benchmark(engine,provider='mock',model=None,repeats=1,case_ids=None,cloud_allowed=False,host=None):
    if type(repeats) is not int or not 1<=repeats<=3: raise ValueError('Repeats 1–3')
    ids=list(CASES) if case_ids is None else list(case_ids)
    if not ids or len(set(ids))!=len(ids) or any(c not in CASES for c in ids): raise ValueError('Invalid case selection')
    if provider=='openai' and not cloud_allowed: raise PermissionError('Explicit cloud consent required')
    records=[dict(run_case(engine,c,provider,model,cloud_allowed,host),repeat=r) for c in ids for r in range(1,repeats+1)]
    passed=sum(x['passed'] for x in records)
    return dict(summary=dict(provider=provider,attempts=len(records),passed=passed,pass_rate=passed/len(records),mean_seconds=sum(x['seconds'] for x in records)/len(records),screen=('PASS_NEGATIVE_CONTROL' if provider=='faulty' else 'PASS_MOCK_SCREEN' if provider=='mock' else 'PASS_LIVE_SYNTHETIC_SCREEN') if passed==len(records) else 'REVIEW_OR_FAIL',full_suite=set(ids)==set(CASES)),records=records)
