import argparse, os
from pathlib import Path
from .providers import MODELS, Config
from .runner import load_environment, run, save_json
from .evaluation import summarize
from .reporting import excel_report


def loopback_host():
    host=os.getenv('OLLAMA_HOST','http://127.0.0.1:11435')
    return host if '://' in host else 'http://'+host


def main():
    load_environment()
    p=argparse.ArgumentParser(description='PEMZI synthetic LLM benchmark (mock by default)')
    p.add_argument('--mode',choices=['mock','faulty','live'],default='mock')
    p.add_argument('--models',nargs='+',choices=MODELS,default=list(MODELS))
    p.add_argument('--repeats',type=int,default=1);p.add_argument('--cases',nargs='+')
    p.add_argument('--cloud-allowed',action='store_true',help='Authorize sending built-in synthetic cases to OpenAI')
    p.add_argument('--host',default=loopback_host());p.add_argument('--context',type=int,default=2048)
    p.add_argument('--input-rate',type=float);p.add_argument('--output-rate',type=float)
    p.add_argument('--watts',type=float,default=100);p.add_argument('--electricity',type=float,default=.20)
    p.add_argument('--hardware-hour',type=float,default=.05);p.add_argument('--speed-target',type=float,default=10)
    p.add_argument('--cost-target',type=float,default=.002)
    a=p.parse_args()
    cfg=Config(host=a.host,context=a.context,cloud_allowed=a.cloud_allowed,input_rate=a.input_rate,output_rate=a.output_rate,watts=a.watts,electricity=a.electricity,hardware_hour=a.hardware_hour,speed_target=a.speed_target,cost_target=a.cost_target)
    def checkpoint(r): save_json(r,Path('outputs/benchmark')/(r['run_id']+'.json'))
    def progress(i,n,r): print(f"{i}/{n} | {r['id']} | schema={r['schema']} | {r['seconds']:.2f}s | {r['error']}",flush=True)
    report=run(a.models,a.repeats,cfg,a.mode,a.cases,progress,checkpoint=checkpoint)
    base=Path('outputs/benchmark')/report['run_id'];base.with_suffix('.xlsx').write_bytes(excel_report(report))
    print('\nMODE:',a.mode,'\nJSON:',base.with_suffix('.json'),'\nEXCEL:',base.with_suffix('.xlsx'))
    for s in summarize(report): print(s['model'],s['status'],f"technical={s['technical_score']:.1f}",s['reasons'])
    print('Open the Streamlit workbench to review valid responses; no live model is ranked without human review.')

if __name__=='__main__': main()
