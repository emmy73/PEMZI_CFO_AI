import hashlib, json, platform, uuid, time
from dataclasses import asdict
from datetime import datetime, timezone
from importlib.metadata import version, PackageNotFoundError
from .cases import CASES
from .providers import MODELS, SYSTEM, SCHEMA, Config, LiveProvider, MockProvider
from .evaluation import evaluate, estimate_cost, WEIGHTS, THRESHOLDS
from . import VERSION


def now(): return datetime.now(timezone.utc).isoformat()
def versions():
    result={}
    for name in ('openai','ollama','pydantic','streamlit','xlsxwriter'):
        try: result[name]=version(name)
        except PackageNotFoundError: result[name]='not installed'
    return result

def run(models, repeats, cfg, mode='mock', case_ids=None, progress=None, provider=None, checkpoint=None):
    models=list(models)
    if not models or len(set(models))!=len(models) or any(m not in MODELS for m in models): raise ValueError('Select unique allowlisted models')
    if type(repeats) is not int or not 1<=repeats<=5: raise ValueError('Repeats must be 1 to 5')
    if mode not in ('mock','faulty','live'): raise ValueError('Unknown mode')
    if mode=='live' and MODELS[0] in models and not cfg.cloud_allowed: raise PermissionError('Explicit synthetic cloud authorization required')
    if case_ids is not None and (len(set(case_ids))!=len(case_ids) or not set(case_ids)<={c.id for c in CASES}):
        raise ValueError("Case IDs must be unique and valid")
    cases=[c for c in CASES if case_ids is None or c.id in case_ids]
    if not cases: raise ValueError('No cases selected')
    if provider is not None and mode=='live': raise ValueError('Custom fixture providers cannot be labeled live')
    p=provider or (LiveProvider(cfg) if mode=='live' else MockProvider(mode=='faulty'))
    report=dict(version=VERSION,run_id=str(uuid.uuid4()),started_at=now(),finished_at=None,mode=mode,models=models,
        planned_repeats=repeats,case_ids=[c.id for c in cases],planned_attempts=len(models)*len(cases)*repeats,
        config=asdict(cfg),policy={"weights":WEIGHTS.copy(),"thresholds":THRESHOLDS.copy()},platform=platform.platform(),python=platform.python_version(),packages=versions(),
        protocol_sha256=hashlib.sha256(json.dumps([SYSTEM,SCHEMA,[asdict(c) for c in CASES]],sort_keys=True).encode()).hexdigest(),runs=[])
    # Sequential, model-blocked; no concurrency or hidden retries. Rotate case order per repeat.
    for model in models:
        for rep in range(1,repeats+1):
            shift=(rep-1)%len(cases)
            for case in cases[shift:]+cases[:shift]:
                start=time.perf_counter();reply=None
                try:
                    reply=p.call(model,case)
                    result=evaluate(reply,case)
                    if reply.actual_model and reply.actual_model!=model:
                        # OpenAI may return a versioned alias; record for review, not automatic equivalence.
                        result['model_identity_note']='Returned '+reply.actual_model+'; requested '+model
                        # Local aliases must be exact; cloud snapshot suffix allowed but visible.
                        if model!=MODELS[0] or not reply.actual_model.startswith(model+'-'):
                            result['critical'].append('unexpected_model_identity')
                except Exception as exc:
                    # No exception bodies: may contain request headers or credentials.
                    status=getattr(exc,'status_code',None)
                    result=dict(schema=0,accuracy=0,grounding=0,risk=0,critical=[],flags=[],signature=None,
                        summary='',recommendations=[],answer=None,review=None,error=type(exc).__name__+(f' (HTTP {status})' if isinstance(status,int) else ''))
                seconds=time.perf_counter()-start
                row=dict(id=f'{model}/{case.id}/{rep}',model=model,case_id=case.id,repeat=rep,at=now(),seconds=seconds,
                    input_tokens=reply.input_tokens if reply else None,output_tokens=reply.output_tokens if reply else None,
                    cached_tokens=reply.cached_tokens if reply else None,actual_model=reply.actual_model if reply else None,
                    completion_reason=reply.completion_reason if reply else None,raw=reply.raw if reply else '',
                    cost_usd=estimate_cost(model,reply,seconds,cfg),**result)
                report['runs'].append(row)
                if checkpoint: checkpoint(report)
                if progress: progress(len(report['runs']),report['planned_attempts'],row)
    report['finished_at']=now()
    if checkpoint: checkpoint(report)
    return report


def load_environment():
    from dotenv import load_dotenv
    from pathlib import Path
    load_dotenv(Path(__file__).resolve().parents[1]/'.env',override=False)


def save_json(report,path):
    from pathlib import Path
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8');tmp.replace(p)
