"""Execute synthetic release checks with evidence. Not a production certification."""
import argparse,datetime,json,os,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',action='store_true');a=p.parse_args();out=ROOT/'outputs'/'step14'/datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ');out.mkdir(parents=True)
 steps=[('dependencies',['-m','pip','check']),('commercial',['-m','pytest','tests/test_commercial.py','-q']),('regressions',['run_regressions.py']),('assurance',['-m','pytest','tests/test_step14_assurance.py','-q']),('document_import',['-m','pytest','tests/test_document_import.py','tests/test_document_batch.py','-q']),('statement_intelligence',['-m','pytest','tests/test_statement_intelligence.py','-q']),('mock_qa',['-m','pemzi_commercial.cli','qa'])]
 if a.browser:steps.append(('native_browser',['assurance/browser_smoke.py']))
 results=[]
 for name,args in steps:
  print('Running '+name,flush=True);start=time.monotonic()
  try:
   with (out/(name+'.log')).open('wb') as f:r=subprocess.run([sys.executable,*args],cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,timeout=1800)
   status='PASS' if r.returncode==0 else 'FAIL'
  except subprocess.TimeoutExpired:status='TIMEOUT'
  results.append({'check':name,'status':status,'seconds':round(time.monotonic()-start,2),'log':name+'.log'});print(status,flush=True)
 if not a.browser:results.append({'check':'native_browser','status':'NOT_RUN'})
 all_pass=all(x['status']=='PASS' for x in results)
 result={'scope':'synthetic local pilot only','python':sys.version.split()[0],'checks':results,'automated_screen':'PASS' if all_pass else 'BLOCKED','production_release':'NO_GO','manual_gates':['Windows working account UAT','independent financial review','dependency advisory review and SBOM','protected backup and actual restore exercise','independent security assessment','privacy and deployment approval']}
 (out/'summary.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));print('Evidence: '+str(out));return int(not all_pass)
if __name__=='__main__':raise SystemExit(main())
