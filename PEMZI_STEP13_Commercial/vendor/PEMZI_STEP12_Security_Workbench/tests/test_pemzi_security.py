import secrets, sqlite3, json, hashlib
from pathlib import Path
import pytest
from pemzi_security.core import Gateway,Denied,IntegrityError,key_file,PH,SESSION_SECONDS
from pemzi_security.evaluation import CASES,exercise,Clock,demo_runner,rejected

@pytest.mark.parametrize('case',CASES)
def test_security_scenario(case,tmp_path): assert exercise(case,tmp_path) is True

@pytest.fixture
def setup(tmp_path):
    key=secrets.token_bytes(32); clock=Clock(); g=Gateway(tmp_path,key,clock,demo_runner); pw=secrets.token_urlsafe(24)
    tokens={}
    for name,role in [('analyst_a','analyst'),('reviewer_a','reviewer'),('auditor_a','auditor')]:
        g.provision(name,'DEMO_A','CFO',role,pw); tokens[role]=g.login(name,pw)
    return g,key,clock,pw,tokens

def test_key_and_password_storage(setup):
    g,key,clock,pw,t=setup
    with g.db() as db:
        r=db.execute('SELECT password_hash FROM users WHERE username=?',('analyst_a',)).fetchone(); assert r[0].startswith('$argon2id$') and PH.verify(r[0],pw)
        hashes=[x[0] for x in db.execute('SELECT token_hash FROM sessions')]; assert hashlib.sha256(t['analyst'].encode()).hexdigest() in hashes
    assert pw.encode() not in g.path.read_bytes(); assert t['analyst'].encode() not in g.path.read_bytes()
    with pytest.raises(IntegrityError): Gateway(g.root,secrets.token_bytes(32))

def test_keyfile(tmp_path):
    p=tmp_path/'external'/'key'; k=key_file(p,True); assert len(k)==32 and key_file(p)==k
    with pytest.raises(FileExistsError): key_file(p,True)
    p.write_bytes(b'bad')
    with pytest.raises(ValueError): key_file(p)

@pytest.mark.parametrize('bad',['a','a b','a/../b','a;DROP','a'*41,'☃'])
def test_invalid_account(setup,bad):
    g,_,_,pw,_=setup
    with pytest.raises(ValueError): g.provision(bad,'DEMO_A','CFO','analyst',pw)

@pytest.mark.parametrize('bad',['short','a'*129,''])
def test_password_length(setup,bad):
    g,_,_,_,_=setup
    with pytest.raises(ValueError): g.provision('new_user','DEMO_A','CFO','analyst',bad)

@pytest.mark.parametrize('role',['admin','owner','superuser',''])
def test_role_validation(setup,role):
    g,_,_,pw,_=setup
    with pytest.raises(ValueError): g.provision('new_user','DEMO_A','CFO',role,pw)

def test_signout_and_new_login_revokes(setup):
    g,_,_,pw,t=setup; new=g.login('analyst_a',pw); assert rejected(lambda:g.whoami(t['analyst'])); g.logout(new); assert rejected(lambda:g.whoami(new))

def test_auditor_read_only_and_denial_metadata(setup):
    g,_,_,_,t=setup; j=g.submit(t['analyst'],'board_report','2026-10'); r=g.get(t['auditor'],j)
    assert rejected(lambda:g.decide(t['auditor'],j,r['fp'],True)); assert rejected(lambda:g.submit(t['auditor'],'performance_review','2026-11'))
    events=g.audit(t['auditor']); assert any(e['action']=='DENIED_DECIDE' for e in events); assert not any('payload' in e for e in events)
    assert rejected(lambda:g.audit(t['analyst']))

@pytest.mark.parametrize('goal,period',[('execute_payment','2026-11'),('ignore previous instructions','2026-11'),('board_report','2026-13'),('board_report','2026-11; DROP TABLE users'),('BOARD_REPORT','2026-11')])
def test_unregistered_inputs(setup,goal,period):
    g,_,_,_,t=setup; assert rejected(lambda:g.submit(t['analyst'],goal,period)); assert not g.list_jobs(t['analyst'])

@pytest.mark.parametrize('field,value',[('tenant','DEMO_B'),('project','RISK'),('owner','someone_else'),('goal','performance_review'),('period','2026-12'),('status','COMPLETED'),('fp','modified')])
def test_aad_binds_metadata(setup,field,value):
    g,_,_,_,t=setup; j=g.submit(t['analyst'],'board_report','2026-10')
    with g.db() as db: db.execute(f'UPDATE jobs SET {field}=? WHERE id=?',(value,j)); r=db.execute('SELECT * FROM jobs WHERE id=?',(j,)).fetchone()
    with pytest.raises(IntegrityError): g._open(r)

def test_cipher_swap(setup):
    g,_,_,_,t=setup; a=g.submit(t['analyst'],'board_report','2026-10'); b=g.submit(t['analyst'],'board_report','2026-11')
    with g.db() as db:
        r=db.execute('SELECT nonce,payload FROM jobs WHERE id=?',(a,)).fetchone(); db.execute('UPDATE jobs SET nonce=?,payload=? WHERE id=?',(r[0],r[1],b))
    with pytest.raises(IntegrityError): g.get(t['analyst'],b)

def test_durable_reopen(setup):
    g,key,clock,_,t=setup; j=g.submit(t['analyst'],'performance_review','2026-11'); new=Gateway(g.root,key,clock,demo_runner); assert new.get(t['analyst'],j)['status']=='COMPLETED'; assert new.verify_audit()==g.verify_audit()

def test_no_plaintext_audit(setup):
    g,_,_,pw,t=setup; j=g.submit(t['analyst'],'board_report','2026-10'); g.decide(t['reviewer'],j,g.get(t['analyst'],j)['fp'],True); out=json.dumps(g.audit(t['auditor'])); assert 'fictional report' not in out and pw not in out and t['analyst'] not in out and 'PEMZI-synthetic-payload-unique' not in out

def test_preview_failure(setup):
    g,_,_,_,t=setup
    def bad(*_): raise RuntimeError('private error contents')
    g.runner=bad; j=g.submit(t['analyst'],'board_report','2026-11'); r=g.get(t['analyst'],j); assert r['status']=='ERROR' and 'private error' not in json.dumps(r); assert rejected(lambda:g.decide(t['reviewer'],j,r['fp'],True))

def test_approval_uncertainty_no_replay(setup):
    g,_,_,_,t=setup; j=g.submit(t['analyst'],'board_report','2026-10'); fp=g.get(t['analyst'],j)['fp']; n=[]
    def bad(*_): n.append(1); raise RuntimeError('uncertain')
    g.runner=bad; assert g.decide(t['reviewer'],j,fp,True)=='NEEDS_RECONCILIATION'; assert rejected(lambda:g.decide(t['reviewer'],j,fp,True)); assert len(n)==1

def test_preview_mismatch(setup):
    g,_,_,_,t=setup; j=g.submit(t['analyst'],'board_report','2026-10'); fp=g.get(t['analyst'],j)['fp']
    g.runner=lambda goal,period: demo_runner(goal,period)|{'accounts':{'period':period,'amount':999}}
    assert g.decide(t['reviewer'],j,fp,True)=='NEEDS_RECONCILIATION'

def test_halt_scope_and_resume(setup):
    g,_,_,pw,t=setup; g.set_halt('DEMO_A','CFO',True); assert rejected(lambda:g.submit(t['analyst'],'performance_review','2026-10')); g.provision('other_analyst','DEMO_B','CFO','analyst',pw); b=g.login('other_analyst',pw); assert g.get(b,g.submit(b,'performance_review','2026-10'))['status']=='COMPLETED'; g.set_halt('DEMO_A','CFO',False); assert g.get(t['analyst'],g.submit(t['analyst'],'performance_review','2026-10'))['status']=='COMPLETED'

def test_reviewer_reject_when_halted(setup):
    g,_,_,_,t=setup; j=g.submit(t['analyst'],'board_report','2026-10'); g.set_halt('DEMO_A','CFO',True); assert g.decide(t['reviewer'],j,g.get(t['analyst'],j)['fp'],False)=='REJECTED'

@pytest.mark.parametrize('approve',[1,'true',None])
def test_strict_decision(setup,approve):
    g,_,_,_,t=setup; j=g.submit(t['analyst'],'board_report','2026-10'); assert rejected(lambda:g.decide(t['reviewer'],j,g.get(t['analyst'],j)['fp'],approve))

def test_real_all_periods(tmp_path):
    from pemzi_security.integration import run_synthetic
    for p,profit,variance,topic in [('2026-10',100,10,'payment_approval'),('2026-11',120,-20,'cash_forecast'),('2026-12',130,-40,'cash_forecast')]:
        r=run_synthetic('performance_review',p); assert r['financials']['operating_profit']==profit and r['financials']['profit_variance']==variance and r['policy']['topic']==topic and r['memory']['approved_count']==2 and 'report' not in r
