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
                    csv_form=page.locator('form[action="/accounts"]');csv_form.locator('input[name=file]').set_input_files(str(ROOT/'samples/management_accounts.csv'));csv_form.locator('input[name=confirm]').check();page.get_by_role('button',name='Calculate and submit for review').click();assert '350.00' in page.locator('body').inner_text();assert 'PENDING' in page.locator('body').inner_text();url=page.url;checks.append('native_csv_upload')
                    assert page.get_by_role('button',name='Download XLSX').count()==0;checks.append('pending_export_hidden')
                    r,review=signin('reviewer_a',pw);review.goto(url);review.locator('input[name=confirm]').check();review.locator('select[name=decision]').select_option('approve');review.get_by_role('button',name='Record decision').click();assert 'APPROVED' in review.locator('body').inner_text();checks.append('native_reviewer_approval')
                    page.reload()
                    for fmt in ['XLSX','DOCX','PDF','JSON']:
                        with page.expect_download() as d:page.get_by_role('button',name='Download '+fmt).click()
                        assert d.value.path().stat().st_size>0;checks.append('native_export_'+fmt.lower())
                    # Separate fictional period prevents duplicate canonical account records.
                    from openpyxl import Workbook
                    w=Workbook(); ws=w.active; ws.append(['period','revenue','expense','budget_revenue','budget_expense']); ws.append(['2027-01',100,80,90,70]); source=root/'document-fixture.xlsx';w.save(source)
                    page.goto(ORIGIN); upload=page.locator('form[action="/documents/preview"]');upload.locator('input[name=file]').set_input_files(str(source));upload.locator('select[name=unit]').select_option('NGN millions');upload.locator('input[name=confirm]').check();upload.get_by_role('button',name='Extract and review document').click()
                    assert 'Review extracted management accounts' in page.locator('body').inner_text();assert '2027-01' in page.locator('textarea[name=text]').input_value();checks.append('native_document_preview')
                    page.locator('textarea[name=note]').fill('Verified all fictional amounts and source units against the original workbook.');page.locator('input[name=confirm]').check();page.get_by_role('button',name='Calculate and submit for independent review').click();assert 'PENDING' in page.locator('body').inner_text();assert 'Document provenance' in page.locator('body').inner_text();doc_url=page.url;assert page.get_by_role('button',name='Download JSON').count()==0;checks.append('native_document_submission_pending')
                    review.goto(doc_url);review.locator('input[name=confirm]').check();review.locator('select[name=decision]').select_option('approve');review.get_by_role('button',name='Record decision').click();assert 'APPROVED' in review.locator('body').inner_text();page.reload()
                    with page.expect_download() as d:page.get_by_role('button',name='Download JSON').click()
                    result=json.loads(d.value.path().read_text(encoding='utf-8'));assert result['data']['document_provenance']['format']=='.xlsx' and result['data']['analysis']['total']['operating_profit']=='20.0000';checks.append('native_document_approval_export')
                    second=root/'batch-feb.csv'; third=root/'batch-mar.csv'
                    second.write_text('period,revenue,expense,budget_revenue,budget_expense\n2027-02,200,150,210,160\n',encoding='utf-8')
                    third.write_text('period,revenue,expense,budget_revenue,budget_expense\n2027-03,300,200,280,210\n',encoding='utf-8')
                    page.goto(ORIGIN);upload=page.locator('form[action="/documents/preview"]');upload.locator('input[name=file]').set_input_files([str(second),str(third)]);upload.locator('select[name=unit]').select_option('NGN millions');upload.locator('input[name=confirm]').check();upload.get_by_role('button',name='Extract and review document').click()
                    assert 'Source documents (upload order)' in page.locator('body').inner_text();assert '2027-02' in page.locator('textarea[name=text]').input_value() and '2027-03' in page.locator('textarea[name=text]').input_value();checks.append('native_batch_preview')
                    page.locator('textarea[name=note]').fill('Verified both synthetic documents, same reporting entity and units.');page.locator('input[name=confirm]').check();page.get_by_role('button',name='Calculate and submit for independent review').click();assert 'PENDING' in page.locator('body').inner_text();batch_url=page.url;assert page.get_by_role('button',name='Download JSON').count()==0;checks.append('native_batch_pending')
                    review.goto(batch_url);review.locator('input[name=confirm]').check();review.locator('select[name=decision]').select_option('approve');review.get_by_role('button',name='Record decision').click();assert 'APPROVED' in review.locator('body').inner_text();page.reload()
                    with page.expect_download() as d:page.get_by_role('button',name='Download JSON').click()
                    result=json.loads(d.value.path().read_text(encoding='utf-8'));assert len(result['data']['document_provenance']['sources'])==2 and result['data']['analysis']['total']['operating_profit']=='150.0000';checks.append('native_batch_approval_export')
                    fi_dir=ROOT/'samples'/'statement_intelligence'
                    page.goto(ORIGIN);upload=page.locator('form[action="/statements/preview"]');upload.locator('input[name=file]').set_input_files([str(fi_dir/'fictional_ctn_structure.xlsx'),str(fi_dir/'fictional_statement_cashflow.csv')]);upload.locator('select[name=unit]').select_option('NGN millions');upload.locator('input[name=confirm]').check();upload.get_by_role('button',name='Prepare and map financial statements').click()
                    assert 'Review comprehensive financial statements' in page.locator('body').inner_text();assert 'DuPont ROE' in page.locator('body').inner_text();assert 'active/linked/embedded package parts excluded' in page.locator('body').inner_text();checks.append('native_statement_static_preview')
                    page.locator('textarea[name=note]').fill('All fictional periods, signs, amounts, scope and units verified against source.');page.locator('input[name=confirm]').check();page.get_by_role('button',name='Recalculate review only').click();assert 'Review comprehensive financial statements' in page.locator('body').inner_text();checks.append('native_statement_recalculate')
                    page.locator('input[name=confirm]').check();page.get_by_role('button',name='Submit financial statements for independent review').click();assert 'PENDING' in page.locator('body').inner_text();assert page.get_by_role('button',name='Download JSON').count()==0;fi_url=page.url;checks.append('native_statement_pending')
                    review.goto(fi_url);review.locator('input[name=confirm]').check();review.locator('select[name=decision]').select_option('approve');review.get_by_role('button',name='Record decision').click();assert 'APPROVED' in review.locator('body').inner_text();page.reload()
                    with page.expect_download() as d:page.get_by_role('button',name='Download JSON').click()
                    result=json.loads(d.value.path().read_text(encoding='utf-8'));assert len(result['data']['statement_provenance']['sources'])==2;assert any(x['metric']=='DuPont ROE' and x['end']=='2027-07-31' and x['value']=='0.195489' for x in result['data']['analysis']['ratios']);checks.append('native_statement_approval_export')
                    b,other=signin('analyst_b',pw);resp=other.goto(url);assert resp.status==403;checks.append('cross_tenant_denied')
                    page.goto(ORIGIN);page.get_by_role('button',name='Sign out').click();assert page.goto(url).status==403;checks.append('logout_revokes_session')
                finally: browser.close()
        finally:
            proc.terminate()
            try:proc.wait(timeout=10)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
    return {'passed':True,'checks':checks,'count':len(checks),'scope':'isolated synthetic native Chromium browser'}
if __name__=='__main__': print(json.dumps(run(),indent=2))
