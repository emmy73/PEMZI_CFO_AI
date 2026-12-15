"""Independent local-pilot release checks. All fixtures use fresh random keys."""
import os,sqlite3,json,secrets,re,time
from contextlib import closing
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from pemzi_commercial.core import Commercial,Denied,IntegrityError
from pemzi_commercial.web import create_app
from reset_pemzi_password import reset_password
ORIGIN='http://127.0.0.1:8509'
ROOT=Path(__file__).resolve().parents[1]
CSV=(ROOT/'samples/management_accounts.csv').read_text()
@pytest.fixture
def fixture(tmp_path):
    key=secrets.token_bytes(32);g=Commercial(tmp_path/'source',key);pw=secrets.token_urlsafe(24)
    for n,t,r in [('analyst_a','DEMO_A','analyst'),('reviewer_a','DEMO_A','reviewer'),('analyst_b','DEMO_B','analyst')]:g.provision(n,t,'CFO',r,pw)
    return g,key,pw

def test_password_reset(fixture):
    g,key,pw=fixture;old=g.login('analyst_a',pw);other=g.login('analyst_b',pw);anchor=g.verify_audit()
    for _ in range(5):
        with pytest.raises(Denied):g.login('analyst_a','wrong')
    new=secrets.token_urlsafe(24);reset_password(g,'analyst_a',new)
    with pytest.raises(Denied):g.whoami(old)
    with pytest.raises(Denied):g.login('analyst_a',pw)
    assert g.whoami(g.login('analyst_a',new))['role']=='analyst';assert g.whoami(other)['tenant']=='DEMO_B';assert g.verify_audit(anchor)['seq']>anchor['seq']

def test_reset_disabled(fixture):
    g,key,pw=fixture;g.disable('analyst_a')
    with pytest.raises(ValueError):reset_password(g,'analyst_a',secrets.token_urlsafe(24))
    with pytest.raises(Denied):g.login('analyst_a',pw)

def test_referrer_and_native_form_contract(fixture):
    g,key,pw=fixture;c=TestClient(create_app(g),base_url=ORIGIN);r=c.get('/');assert r.headers['Referrer-Policy']=='same-origin';assert 'no-store' in r.headers['Cache-Control'];cf=re.search(r'name="csrf" value="([^"]+)"',r.text)[1]
    for origin in ('null','http://evil.test'):
        assert c.post('/login',headers={'Origin':origin},data={'csrf':cf,'username':'analyst_a','password':pw}).status_code==403
    assert c.post('/login',headers={'Origin':ORIGIN},data={'csrf':'wrong','username':'analyst_a','password':pw}).status_code==403
    assert 'Financial operations dashboard' in c.post('/login',headers={'Origin':ORIGIN},data={'csrf':cf,'username':'analyst_a','password':pw}).text

def test_backup_restore(fixture,tmp_path):
    g,key,pw=fixture;a=g.login('analyst_a',pw);r=g.login('reviewer_a',pw);aid=g.submit_accounts(a,CSV);g.decide_asset(r,aid,g.get_asset(r,aid)['fp'],True);anchor=g.verify_audit();dest=tmp_path/'restore';dest.mkdir()
    with closing(sqlite3.connect(g.path)) as src,closing(sqlite3.connect(dest/'security.sqlite3')) as dst:src.backup(dst);assert dst.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
    with pytest.raises(IntegrityError):Commercial(dest,secrets.token_bytes(32))
    restored=Commercial(dest,key);assert restored.verify_audit(anchor)==anchor
    # Never serve a restore with resurrected sessions. This is isolated fixture only.
    with restored.db() as db:
        db.execute('BEGIN IMMEDIATE');db.execute('DELETE FROM sessions');restored._event(db,'RESTORE_SESSION_REVOKE','OPERATOR')
    with pytest.raises(Denied):restored.whoami(a)
    r2=restored.login('reviewer_a',pw);raw,_=restored.export(r2,aid,'json');assert json.loads(raw)['data']['analysis']['total']['profit_variance']=='-50.0000';assert g.whoami(a)['username']=='analyst_a';assert restored.verify_audit(anchor)['seq']>anchor['seq']

def test_independent_finance_reconciliation(fixture):
    g,key,pw=fixture;a=g.login('analyst_a',pw);aid=g.submit_accounts(a,CSV);t=g.get_asset(a,aid)['data']['analysis']['total'];assert t['operating_profit']=='350.0000';assert t['profit_variance']=='-50.0000'

def test_small_concurrent_read_screen(fixture):
    g,key,pw=fixture;a=g.login('analyst_a',pw);b=g.login('analyst_b',pw);aid=g.submit_accounts(a,CSV)
    def read(i):
        if i%2:
            try:g.get_asset(b,aid)
            except Denied:return True
            return False
        return g.get_asset(a,aid)['id']==aid
    with ThreadPoolExecutor(max_workers=4) as ex:assert all(ex.map(read,range(24)))
    assert g.verify_audit()['seq']>0
