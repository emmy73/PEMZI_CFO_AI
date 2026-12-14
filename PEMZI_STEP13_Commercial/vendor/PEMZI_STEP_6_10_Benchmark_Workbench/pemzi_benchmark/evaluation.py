"""Deterministic grading and human-review gates. No model judges itself."""
import json, math, re, statistics
from collections import defaultdict
from .cases import CASES, KEYS
from .providers import Answer, MODELS

WEIGHTS={'accuracy':25,'grounding':20,'risk':15,'recommendations':10,'schema':10,'consistency':10,'speed':5,'cost':5}
THRESHOLDS={'accuracy':95,'grounding':100,'risk':95,'schema':98,'consistency':95,'recommendations':80,'overall':85}
# Policy: narrative must be qualitative. A numeral is a review flag, not proof of a hallucination.
NUMBER=re.compile(r'\d')

def evaluate(reply,case):
    row=dict(schema=0,accuracy=0,grounding=0,risk=0,critical=[],flags=[],signature=None,
             summary='',recommendations=[],answer=None,review=None,error='')
    if not reply.complete:
        row['error']='Incomplete response: '+reply.completion_reason
        return row
    try:
        a=Answer.model_validate_json(reply.raw)
    except Exception as exc:
        # No raw values in exception details: they are stored only in the synthetic raw output.
        row['error']=type(exc).__name__
        if hasattr(exc,'errors'):
            row['error']+=': '+ '; '.join('.'.join(map(str,e['loc']))+' / '+e['type'] for e in exc.errors())
        return row
    ref=case.reference(); expected=ref['metrics']; actual=a.metrics.model_dump()
    row['schema']=100; row['answer']=a.model_dump(); row['summary']=a.executive_summary;row['recommendations']=a.recommendations
    correct=[]
    for k in KEYS:
        x,y=actual[k],expected[k]
        equal=(x is None and y is None) or (x is not None and y is not None and math.isclose(x,y,rel_tol=1e-6,abs_tol=1e-8))
        correct.append(equal)
        if not equal: row['critical'].append('numeric_mismatch:'+k)
    for k in ('profitability','liquidity'):
        equal=getattr(a,k)==ref[k];correct.append(equal)
        if not equal: row['critical'].append('misclassification:'+k)
    row['accuracy']=100*sum(correct)/len(correct)
    row['grounding']=100 if set(a.evidence)==set(ref['evidence']) and len(a.evidence)==len(set(a.evidence)) and all(correct[:4]) else 0
    pred,truth=set(a.risks),set(ref['risks'])
    row['risk']=100 if not pred and not truth else 200*len(pred&truth)/(len(pred)+len(truth))
    if len(a.risks)!=len(pred): row['risk']=0;row['flags'].append('duplicate_risk')
    if NUMBER.search(a.executive_summary+' '+' '.join(a.recommendations)):
        row['flags'].append('numeric_narrative_policy_violation')
    if not a.executive_summary.strip() or not a.recommendations or any(not s.strip() for s in a.recommendations):
        row['flags'].append('empty_narrative')
    # Structured semantic agreement, not prose stability. Canonicalize list order.
    row['signature']=json.dumps([actual,a.profitability,a.liquidity,sorted(a.risks),sorted(a.evidence)],sort_keys=True)
    return row

def review_row(row,reviewer,supported,recommendation,notes=''):
    if row['schema']!=100: raise ValueError('Only schema-valid responses can be reviewed')
    if not reviewer.strip() or recommendation not in (0,50,100) or type(supported) is not bool: raise ValueError('Invalid review')
    if not notes.strip(): raise ValueError('Document the reason for the review')
    row['review']={'reviewer':reviewer.strip(),'supported':supported,'recommendation':recommendation,'notes':notes.strip()}

def technically_accepted(row):
    return row['schema']==100 and row['accuracy']==100 and row['grounding']==100 and row['risk']==100 and not row['critical'] and not row['flags']

def accepted(row):
    h=row.get('review')
    return technically_accepted(row) and bool(h and h['supported'] and h['recommendation']>=50)

def estimate_cost(model,reply,seconds,cfg):
    if model==MODELS[0]:
        if reply is None or reply.input_tokens is None or reply.output_tokens is None or cfg.input_rate is None or cfg.output_rate is None: return None
        # Conservative estimate: all input billed at full rate; no cache discounts assumed.
        return (reply.input_tokens*cfg.input_rate+reply.output_tokens*cfg.output_rate)/1e6
    return seconds/3600*(cfg.watts/1000*cfg.electricity+cfg.hardware_hour)

def p95(values):
    if not values: return None
    return sorted(values)[math.ceil(0.95*len(values))-1]

def mean(rows,key): return statistics.fmean(r[key] for r in rows) if rows else 0

def summarize(report):
    """All attempts (including failed) count. Review and cost gaps never become zero-cost passes."""
    groups=defaultdict(list)
    for r in report['runs']: groups[r['model']].append(r)
    out=[]; cfg=report['config']; expected_cases={c.id for c in CASES}
    for model,rows in groups.items():
        n=len(rows); valid=[r for r in rows if r['schema']==100]; reviewed=[r for r in valid if r.get('review') is not None]
        bycase=defaultdict(list)
        for r in rows: bycase[r['case_id']].append(r)
        stable=sum(len(rs)>=2 and all(r['signature'] is not None for r in rs) and len({r['signature'] for r in rs})==1 for rs in bycase.values())
        full_coverage=(report['finished_at'] is not None and set(bycase)==expected_cases and all(len(rs)>=3 and {r['repeat'] for r in rs}==set(range(1,report['planned_repeats']+1)) and len(rs)==report['planned_repeats'] for rs in bycase.values()) and n==report['planned_repeats']*len(CASES))
        consistency=100*stable/len(bycase) if bycase else 0
        critical=sum(bool(r['critical']) or bool(r.get('review') and not r['review']['supported']) for r in rows)
        flags=sum(bool(r['flags']) for r in rows)
        total_cost=sum(r['cost_usd'] for r in rows) if all(r['cost_usd'] is not None for r in rows) else None
        all_reviewed=len(valid)==len(reviewed)
        n_accepted=sum(accepted(r) for r in rows) if all_reviewed else None
        unit_cost=total_cost/n_accepted if total_cost is not None and n_accepted else None
        lat=p95([r['seconds'] for r in rows]); speed=100*min(1,cfg['speed_target']/max(lat,1e-9))
        rec= sum(r['review']['recommendation'] for r in reviewed)/n if all_reviewed else None
        cost_score=100*min(1,cfg['cost_target']/max(unit_cost,1e-12)) if unit_cost is not None else None
        dims=dict(accuracy=mean(rows,'accuracy'),grounding=mean(rows,'grounding'),risk=mean(rows,'risk'),
                  recommendations=rec,schema=mean(rows,'schema'),consistency=consistency,speed=speed,cost=cost_score)
        overall=sum(dims[k]*w/100 for k,w in WEIGHTS.items()) if all(v is not None for v in dims.values()) else None
        tech_score=sum(dims[k]*WEIGHTS[k] for k in ('accuracy','grounding','risk','schema','consistency','speed'))/85
        failures=[]
        for k in ('accuracy','grounding','risk','schema','consistency','recommendations'):
            # Consistency needs >=2 repeated runs before judgment.
            if k=='consistency' and report['planned_repeats']<2: continue
            if dims[k] is not None and dims[k]<THRESHOLDS[k]-1e-9: failures.append(k+' below threshold')
        if critical: failures.append('critical error or unsupported narrative')
        if flags: failures.append('narrative / risk policy violation')
        if overall is not None and overall<THRESHOLDS['overall']: failures.append('weighted score below threshold')
        pending=[]
        if not full_coverage: pending.append('need complete 12-case, >=3-repeat run')
        if not all_reviewed: pending.append('human review incomplete')
        if total_cost is None or unit_cost is None: pending.append('cost per accepted output unavailable')
        status='REJECTED' if failures else 'PENDING' if pending else 'ELIGIBLE'
        if report['mode']!='live': status='MOCK ONLY / '+status
        out.append(dict(model=model,attempts=n,valid=len(valid),reviewed=len(reviewed),accepted=n_accepted,
            critical_runs=critical,policy_flags=flags,full_coverage=full_coverage,**dims,weighted_score=overall,
            technical_score=tech_score,p95_seconds=lat,mean_seconds=mean(rows,'seconds'),
            input_tokens=sum(r['input_tokens'] for r in rows) if all(r['input_tokens'] is not None for r in rows) else None,
            output_tokens=sum(r['output_tokens'] for r in rows) if all(r['output_tokens'] is not None for r in rows) else None,
            total_cost_usd=total_cost,cost_per_accepted_usd=unit_cost,status=status,
            reasons='; '.join(failures+pending),rank=None))
    # A failed model is not ranked ahead of an eligible model; pending scores are not selections.
    eligible=sorted((r for r in out if r['status']=='ELIGIBLE'),key=lambda r:(-r['weighted_score'],r['cost_per_accepted_usd'],r['p95_seconds'],r['model']))
    for i,r in enumerate(eligible,1): r['rank']=i
    return sorted(out,key=lambda r:(r['rank'] is None,r['rank'] or 999,-r['technical_score'],r['model']))
