import argparse,json
from datetime import datetime,timezone
from pathlib import Path
from .engine import Engine
from .evaluation import benchmark
from .cases import CASES

def main():
    p=argparse.ArgumentParser(); p.add_argument('--provider',choices=['mock','faulty','openai','ollama'],default='mock'); p.add_argument('--model'); p.add_argument('--case',choices=list(CASES)); p.add_argument('--repeats',type=int,default=1); p.add_argument('--host'); p.add_argument('--cloud-allowed',action='store_true'); p.add_argument('--export',action='store_true'); p.add_argument('--output',default='outputs/tools'); a=p.parse_args()
    e=Engine(a.output); r=benchmark(e,a.provider,a.model,a.repeats,[a.case] if a.case else None,a.cloud_allowed,a.host); print(json.dumps(r['summary'],indent=2))
    for row in r['records']:
        print(row['case'],row['status'], 'PASS' if row['passed'] else 'FAIL', row['reason'])
    if a.export:
        path=Path(a.output)/('benchmark_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'.json'); path.write_text(json.dumps(r,indent=2),encoding='utf-8'); print('Export:',path)
    return 0 if r['summary']['passed']==r['summary']['attempts'] else 1
if __name__=='__main__': raise SystemExit(main())
