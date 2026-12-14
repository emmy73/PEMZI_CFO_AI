"""Offline QA for original STEP 6/7 components, independent of operational data."""
from pathlib import Path
from tempfile import TemporaryDirectory
from pemzi_benchmark.providers import MODELS,Config
from pemzi_benchmark.runner import run as model_run
from pemzi_prompt_lab import registry
from pemzi_prompt_lab.runner import run as prompt_run

def run_qa():
    model=model_run([MODELS[0]],1,Config(),mode='mock'); prompt=[]
    with TemporaryDirectory() as t:
        db=Path(t)/'prompt.sqlite3'; registry.init(db)
        for domain in registry.DOMAINS:
            r=prompt_run(db,domain,1); prompt+=r['attempts']
    model_pass=sum(x['schema']==100 and x['accuracy']==100 and x['grounding']==100 and not x['critical'] and not x['error'] for x in model['runs'])
    prompt_pass=sum(x['passed'] for x in prompt)
    return {'mode':'offline_mock_only','model_attempts':len(model['runs']),'model_passes':model_pass,'prompt_attempts':len(prompt),'prompt_passes':prompt_pass,'passed':model_pass==len(model['runs']) and prompt_pass==len(prompt),'note':'No live model qualification or prompt activation. No operational data used.'}
