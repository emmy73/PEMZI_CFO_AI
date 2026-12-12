import argparse, json
from pathlib import Path
from .core import Store
from .engine import ask, benchmark
from .providers import config

def main():
    p=argparse.ArgumentParser(description='PEMZI local RAG workbench'); p.add_argument('--db',default='outputs/rag/knowledge.sqlite3'); p.add_argument('--provider',choices=['extractive','mock','faulty','ollama','openai'],default='extractive'); p.add_argument('--model'); p.add_argument('--host'); p.add_argument('--hybrid',action='store_true'); p.add_argument('--cloud-allowed',action='store_true',help='Confirm bundled synthetic data and question only; cloud cost applies'); p.add_argument('--repeats',type=int,default=1); p.add_argument('--k',type=int,default=3); p.add_argument('--question'); p.add_argument('--scope',default='DEMO'); p.add_argument('--export',action='store_true',help='Save full source excerpts and questions locally'); a=p.parse_args()
    if a.provider=='openai' and (not a.cloud_allowed or a.scope!='DEMO'): p.error('OpenAI requires DEMO scope and --cloud-allowed')
    if a.provider=='openai' and a.question: p.error('CLI cloud mode supports bundled benchmark questions only')
    model=a.model or (config()['model'] if a.provider=='openai' else 'llama3.2:3b' if a.provider=='ollama' else a.provider)
    s=Store(a.db); s.seed()
    if a.question:
        r=ask(s,a.scope,a.question,a.provider,model,a.k,a.hybrid,a.cloud_allowed,a.host); print(json.dumps(r,indent=2,ensure_ascii=True)); rc=0 if r['status'] in ('ABSTAIN','DRAFT_FOR_REVIEW') else 1
    else:
        if a.scope!='DEMO': p.error('Benchmark is DEMO only')
        r=benchmark(s,a.provider,model,a.repeats,a.k,a.hybrid,a.cloud_allowed,a.host); print(json.dumps(r['summary'],indent=2));
        for row in r['records']:
            if not row['passed']: print(row['case'],row['repeat'],row['status'],row['reason'])
        rc=0 if r['summary']['screen']=='PASS_SYNTHETIC_SCREEN' else 1
    if a.export:
        from datetime import datetime, timezone
        out=Path(a.db).parent/('rag_run_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'.json'); out.write_text(json.dumps(r,indent=2,ensure_ascii=False),encoding='utf-8'); print('Export:',out)
    return rc
if __name__=='__main__': raise SystemExit(main())
