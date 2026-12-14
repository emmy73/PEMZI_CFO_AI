"""Run each original packaged test suite in a separate process."""
import os,sys,subprocess
from pathlib import Path
from pemzi_commercial import ROOT,FOLDERS
base=ROOT/'vendor'; paths=[str(base/f) for f in FOLDERS]
env=os.environ.copy();env['PYTHONPATH']=os.pathsep.join([str(ROOT),*paths]); failed=False
for f in FOLDERS:
    print('\n=== '+f+' ===',flush=True)
    p=subprocess.run([sys.executable,'-m','pytest','tests','-q'],cwd=base/f,env=env);failed|=p.returncode!=0
raise SystemExit(int(failed))
