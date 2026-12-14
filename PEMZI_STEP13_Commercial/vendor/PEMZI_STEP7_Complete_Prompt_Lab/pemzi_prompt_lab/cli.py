import argparse,json,os
from pathlib import Path
from dotenv import load_dotenv
from . import registry
from .cases import DOMAINS
from .runner import run

def main():
    p=argparse.ArgumentParser(description='PEMZI synthetic prompt evaluations')
    p.add_argument('--provider',choices=['mock','faulty','ollama','openai'],default='mock'); p.add_argument('--model'); p.add_argument('--domain',choices=[*DOMAINS,'all'],default='CFO'); p.add_argument('--version',type=int,default=1); p.add_argument('--repeats',type=int,default=1); p.add_argument('--cloud-allowed',action='store_true'); p.add_argument('--db',default='outputs/prompt_lab/prompt_lab.sqlite3'); p.add_argument('--case',action='append'); a=p.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1]/'.env'); registry.init(a.db)
    model=a.model or ('mock' if a.provider in ('mock','faulty') else os.getenv('OPENAI_MODEL','gpt-6-luna') if a.provider=='openai' else 'llama3.2:3b')
    results=[]
    for d in (DOMAINS if a.domain=='all' else [a.domain]):
        r=run(a.db,d,a.version,a.provider,model,a.repeats,a.case,a.cloud_allowed)
        print(json.dumps({'id':r['id'],'domain':d,'attempts':len(r['attempts']),'passed':sum(x['passed'] for x in r['attempts']),'gate':registry.eligibility(r,{})},indent=2)); results+=r['attempts']
    return 0 if all(x['passed'] for x in results) else 1

if __name__=='__main__': raise SystemExit(main())
