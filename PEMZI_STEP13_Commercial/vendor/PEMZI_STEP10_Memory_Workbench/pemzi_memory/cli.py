import argparse
import json
from pathlib import Path
from datetime import datetime, timezone
from .core import MemoryStore,Scope
from .evaluation import benchmark
from .integration import demo_context

def main():
    p=argparse.ArgumentParser(description='PEMZI Step 10 deterministic memory lab')
    p.add_argument('--repeats',type=int,default=1); p.add_argument('--export',action='store_true'); p.add_argument('--integration',action='store_true'); args=p.parse_args()
    if args.integration:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            s=MemoryStore(Path(tmp)/'memory.sqlite3'); scope=Scope('DEMO_A','CFO','ANALYST_A')
            x=s.propose(scope,'display_scale','millions'); s.decide(scope,x,True)
            result=demo_context(s,scope,'2026-11','cash_forecast')
        print(json.dumps(result,indent=2)); return 0
    result=benchmark(args.repeats); print(json.dumps(result['summary'],indent=2))
    for r in result['records']:
        if not r['passed']: print(r['case'],r['repeat'],r['error_type'])
    if args.export:
        out=Path('outputs/memory'); out.mkdir(parents=True,exist_ok=True); dest=out/f"memory_benchmark_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')}.json"; dest.write_text(json.dumps(result,indent=2),encoding='utf-8'); print('Export:',dest)
    return 0 if result['summary']['pass_rate']==1 else 1

if __name__=='__main__': raise SystemExit(main())
