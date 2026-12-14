"""Independent deterministic control scenarios; ephemeral accounts and synthetic inputs."""
from tempfile import TemporaryDirectory
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib, json, secrets, time
from .core import Gateway,Denied,IntegrityError

CASES=('AUTH','LOCK','EXPIRY','REVOCATION','ROLE','TENANT','PROJECT','OWNER','APPROVAL','REJECTION','DUPLICATE','HALT','CIPHER','AUDIT','ANCHOR','CONCURRENCY','QUARANTINE','INTEGRATION')
class Clock:
    def __init__(self): self.value=1000000.0
    def __call__(self): return self.value

def rejected(fn,exc=Denied):
    try: fn()
    except exc: return True
    return False

def demo_runner(goal,period):
    r={'financials':{'profit':120},'accounts':{'period':period,'amount':540},'marker':'PEMZI-synthetic-payload-unique'}
    if goal=='board_report': r['report']={'markdown':'fictional report','sha256':hashlib.sha256(b'fictional report').hexdigest()}
    return r

def exercise(case,root):
    clock=Clock(); key=secrets.token_bytes(32); calls=[]
    def runner(goal,period): calls.append(goal); return demo_runner(goal,period)
    g=Gateway(root,key,clock,runner); pw=secrets.token_urlsafe(24)
    def account(name,tenant='DEMO_A',project='CFO',role='analyst'):
        g.provision(name,tenant,project,role,pw); return g.login(name,pw)
    a=account('analyst_a')
    if case=='AUTH': return g.whoami(a)['role']=='analyst' and rejected(lambda:g.login('analyst_a','wrong')) and rejected(lambda:g.whoami('fake'))
    if case=='LOCK':
        for _ in range(5): assert rejected(lambda:g.login('analyst_a','wrong'))
        assert rejected(lambda:g.login('analyst_a',pw)); clock.value+=301; return g.whoami(g.login('analyst_a',pw))['username']=='analyst_a'
    if case=='EXPIRY': clock.value+=1800; return rejected(lambda:g.whoami(a))
    if case=='REVOCATION': g.disable('analyst_a'); return rejected(lambda:g.whoami(a)) and rejected(lambda:g.login('analyst_a',pw))
    if case=='INTEGRATION':
        g.runner=None; j=g.submit(a,'board_report','2026-11'); pending=g.get(a,j); rv=account('reviewer_a',role='reviewer'); assert 'approved_result' not in pending['data']; assert pending['data']['preview']['financials']['operating_profit']==120
        assert g.decide(rv,j,pending['fp'],True)=='COMPLETED'; out=g.get(a,j)['data']['approved_result']; return out['financials']['profit_variance']==-20 and hashlib.sha256(out['report']['markdown'].encode()).hexdigest()==out['report']['sha256']
    j=g.submit(a,'board_report','2026-11'); fp=g.get(a,j)['fp']
    if case=='ROLE': return rejected(lambda:g.decide(a,j,fp,True)) and rejected(lambda:g.submit(a,'execute_payment','2026-11')) and calls==['performance_review']
    if case in ('TENANT','PROJECT','OWNER'):
        b=account('other_user',tenant='DEMO_B' if case=='TENANT' else 'DEMO_A',project='RISK' if case=='PROJECT' else 'CFO',role='analyst' if case=='OWNER' else 'reviewer'); return rejected(lambda:g.get(b,j)) and not g.list_jobs(b) and rejected(lambda:g.decide(b,j,fp,True))
    if case=='APPROVAL':
        b=account('reviewer_a',role='reviewer'); assert rejected(lambda:g.decide(b,j,'wrong',True)); assert 'approved_result' not in g.get(a,j)['data']; return g.decide(b,j,fp,True)=='COMPLETED' and calls==['performance_review','board_report'] and rejected(lambda:g.decide(b,j,fp,True))
    if case=='REJECTION': b=account('reviewer_a',role='reviewer'); return g.decide(b,j,fp,False)=='REJECTED' and calls==['performance_review'] and 'approved_result' not in g.get(a,j)['data']
    if case=='DUPLICATE': b=account('other_user'); return rejected(lambda:g.submit(b,'board_report','2026-11')) and calls==['performance_review']
    if case=='HALT': b=account('reviewer_a',role='reviewer'); g.set_halt('DEMO_A','CFO',True); return rejected(lambda:g.submit(a,'performance_review','2026-12')) and rejected(lambda:g.decide(b,j,fp,True)) and calls==['performance_review']
    if case=='CIPHER':
        assert b'PEMZI-synthetic-payload-unique' not in Path(g.path).read_bytes()
        with g.db() as db: db.execute('UPDATE jobs SET payload=? WHERE id=?',(b'bad',j))
        return rejected(lambda:g.get(a,j),IntegrityError)
    if case=='AUDIT':
        with g.db() as db: db.execute("UPDATE audit SET body='{}' WHERE seq=1")
        return rejected(g.verify_audit,IntegrityError) and rejected(lambda:g.whoami(a),IntegrityError)
    if case=='ANCHOR':
        anchor=g.verify_audit(); g.logout(a); assert g.verify_audit(anchor)['seq']>anchor['seq']
        with g.db() as db: db.execute('DELETE FROM audit WHERE seq>=?',(anchor['seq'],))
        return rejected(lambda:g.verify_audit(anchor),IntegrityError)
    if case=='CONCURRENCY':
        b=account('reviewer_a',role='reviewer'); c=account('reviewer_b',role='reviewer')
        def attempt(t):
            try: return g.decide(t,j,fp,True)
            except Denied: return 'DENIED'
        with ThreadPoolExecutor(2) as pool: results=list(pool.map(attempt,(b,c)))
        return sorted(results)==['COMPLETED','DENIED'] and calls.count('board_report')==1
    if case=='QUARANTINE':
        # Inject an authenticated interrupted checkpoint as trusted test operator.
        with g.db() as db:
            db.execute('BEGIN IMMEDIATE'); row=db.execute('SELECT * FROM jobs WHERE id=?',(j,)).fetchone(); g._update(db,row,'RUNNING_APPROVED',g._open(row),'TEST','INJECT_INTERRUPTION')
        b=account('reviewer_a',role='reviewer'); assert rejected(lambda:g.quarantine(j,'no')); g.quarantine(j,'WORKERS_STOPPED'); return g.get(a,j)['status']=='NEEDS_RECONCILIATION' and rejected(lambda:g.decide(b,j,fp,True)) and calls==['performance_review']
    raise ValueError('Unknown case')

def benchmark(repeats=1):
    if type(repeats) is not int or not 1<=repeats<=3: raise ValueError('Repeats must be 1–3')
    results=[]
    for i in range(repeats):
        for case in CASES:
            start=time.monotonic()
            with TemporaryDirectory(prefix='pemzi12-evaluation-') as d:
                try: passed=exercise(case,d) is True; reason='Expected control outcome' if passed else 'Unexpected control outcome'
                except Exception as e: passed=False; reason=type(e).__name__
            results.append({'case':case,'repeat':i+1,'passed':passed,'reason':reason,'seconds':round(time.monotonic()-start,4)})
    n=sum(r['passed'] for r in results)
    return {'mode':'synthetic_security_controls','distinct_cases':len(CASES),'attempts':len(results),'passed':n,'screen':'PASS_SYNTHETIC_SCREEN' if n==len(results) else 'REVIEW_OR_FAIL','results':results}
