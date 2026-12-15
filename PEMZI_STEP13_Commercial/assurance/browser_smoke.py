"""Actual browser UAT using isolated synthetic data and the fixed loopback origin.
Never targets the working store. Refuses to run while port 8509 is occupied.
"""
import os, sys, tempfile, subprocess, time, socket, json, secrets
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT))
from pemzi_commercial.core import Commercial
from reset_pemzi_password import reset_password
from playwright.sync_api import sync_playwright
import httpx
ORIGIN='http://127.0.0.1:8509'

def port_open(port):
    with socket.socket() as s:
        s.settimeout(.3); return s.connect_ex(('127.0.0.1',port))==0

def run():
    if port_open(8509): raise RuntimeError('Stop existing port 8509 server before isolated browser test')
    checks=[]
    with tempfile.TemporaryDirectory(prefix='pemzi14-browser-') as tmp:
        root=Path(tmp); key=root/'fixture.key'; key.write_bytes(secrets.token_bytes(32)); g=Commercial(root/'store',key.read_bytes())
        pw=secrets.token_urlsafe(24); replacement=secrets.token_urlsafe(24)
        g.provision('analyst_a','DEMO_A','CFO','analyst',pw);g.provision('reviewer_a','DEMO_A','CFO','reviewer',pw);g.provision('analyst_b','DEMO_B','CFO','analyst',pw)
        reset_password(g,'analyst_a',replacement)
        env=os.environ.copy();env['PEMZI_COMMERCIAL_ROOT']=str(root/'store');env['PEMZI_COMMERCIAL_KEY_FILE']=str(key)
        proc=subprocess.Popen([sys.executable,'-m','pemzi_commercial.cli','serve'],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            with httpx.Client(trust_env=False,timeout=1) as c:
                for _ in range(80):
                    if proc.poll() is not None: raise RuntimeError('Isolated server stopped')
                    try:
                        if c.get(ORIGIN).status_code==200: break
                    except httpx.HTTPError: pass
                    time.sleep(.15)
                else: raise RuntimeError('Isolated server unavailable')
            with sync_playwright() as p:
                exe=os.environ.get('PEMZI_TEST_CHROMIUM'); kw={'executable_path':exe} if exe else {}; browser=p.chromium.launch(**kw)
                try:
                    def signin(name,password):
                        ctx=browser.new_context(accept_downloads=True); page=ctx.new_page(); page.goto(ORIGIN);page.locator('input[name=username]').fill(name);page.locator('input[name=password]').fill(password);page.get_by_role('button',name='Sign in').click();assert 'Financial operations dashboard' in page.locator('body').inner_text();return ctx,page
                    a,page=signin('analyst_a',replacement);checks.append('native_form_login_after_reset')
                    page.locator('input[name=file]').set_input_files(str(ROOT/'samples/management_accounts.csv'));page.locator('input[name=confirm]').first.check();page.get_by_role('button',name='Calculate and submit for review').click();assert '350.00' in page.locator('body').inner_text();assert 'PENDING' in page.locator('body').inner_text();url=page.url;checks.append('native_csv_upload')
                    assert page.get_by_role('button',name='Download XLSX').count()==0;checks.append('pending_export_hidden')
                    r,review=signin('reviewer_a',pw);review.goto(url);review.locator('input[name=confirm]').check();review.locator('select[name=decision]').select_option('approve');review.get_by_role('button',name='Record decision').click();assert 'APPROVED' in review.locator('body').inner_text();checks.append('native_reviewer_approval')
                    page.reload()
                    for fmt in ['XLSX','DOCX','PDF','JSON']:
                        with page.expect_download() as d:page.get_by_role('button',name='Download '+fmt).click()
                        assert d.value.path().stat().st_size>0;checks.append('native_export_'+fmt.lower())
                    b,other=signin('analyst_b',pw);resp=other.goto(url);assert resp.status==403;checks.append('cross_tenant_denied')
                    page.goto(ORIGIN);page.get_by_role('button',name='Sign out').click();assert page.goto(url).status==403;checks.append('logout_revokes_session')
                finally: browser.close()
        finally:
            proc.terminate()
            try:proc.wait(timeout=10)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
    return {'passed':True,'checks':checks,'count':len(checks),'scope':'isolated synthetic native Chromium browser'}
if __name__=='__main__': print(json.dumps(run(),indent=2))
