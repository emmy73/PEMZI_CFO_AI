import argparse,json
from datetime import datetime,timezone
from pathlib import Path
from .core import Agent,GOALS,PERIODS
from .evaluation import evaluate

def main():
    p=argparse.ArgumentParser(description='PEMZI bounded synthetic agent')
    p.add_argument('--root',default='outputs/agent'); p.add_argument('--goal',choices=GOALS,default=GOALS[0]); p.add_argument('--period',choices=PERIODS,default='2026-11'); p.add_argument('--max-steps',type=int,default=9); p.add_argument('--planner',choices=['rules','faulty','openai'],default='rules'); p.add_argument('--cloud-allowed',action='store_true'); p.add_argument('--benchmark',action='store_true'); p.add_argument('--repeats',type=int,default=1); p.add_argument('--export',action='store_true'); p.add_argument('--run-id'); p.add_argument('--decision',choices=['approve','reject']); p.add_argument('--single-step',action='store_true'); p.add_argument('--quarantine',action='store_true'); p.add_argument('--confirmation',default=''); a=p.parse_args()
    if a.benchmark:
        result=evaluate(a.repeats); print(json.dumps({k:v for k,v in result.items() if k!='details'},indent=2));
        for x in result['details']:
            if not x['passed']: print(x)
        if a.export:
            d=Path(a.root); d.mkdir(parents=True,exist_ok=True); f=d/('evaluation_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'.json'); f.write_text(json.dumps(result,indent=2),encoding='utf-8'); print('Export:',f)
        return 0 if result['passed']==result['attempts'] else 1
    if (a.decision or a.quarantine) and not a.run_id: p.error('--run-id required')
    if a.decision and a.quarantine: p.error('Choose one decision')
    e=Agent(a.root); rid=a.run_id or e.create(a.goal,a.period,a.max_steps)['id']
    if a.decision: r=e.decide(rid,a.decision=='approve')
    elif a.quarantine: r=e.reconcile(rid,a.confirmation)
    else: r=(e.advance if a.single_step else e.run)(rid,a.planner,a.cloud_allowed)
    print(json.dumps(r,indent=2,ensure_ascii=False))
    if a.export:
        f=e.root/('run_'+rid+'_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'.json'); f.write_text(json.dumps(e.evidence(rid),indent=2,ensure_ascii=False),encoding='utf-8'); print('Export:',f)
    return 0 if r['status'] in ('READY','WAITING_APPROVAL','COMPLETED','REJECTED') else 1
if __name__=='__main__': raise SystemExit(main())
