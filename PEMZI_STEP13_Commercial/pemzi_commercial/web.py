"""Single local browser entry point. No exposed developer or arbitrary tool routes."""
import html, hmac, hashlib, json, os, secrets, csv
from pathlib import Path
from urllib.parse import parse_qs
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.datastructures import UploadFile
from starlette.concurrency import run_in_threadpool
from pemzi_security.core import Denied, IntegrityError, SESSION_SECONDS
from .core import Commercial
from . import ROOT
from .documents import MAX_FILE, MAX_FILES, MAX_BATCH, FORMATS, DocumentError
from .statements import FORMATS_FI, MAX_PROOF as FI_PROOF, MAX_REVIEW_BODY, MAX_MAPPING, METRICS, map_records, canonical_records, evaluate as evaluate_fi
from .statement_reports import dashboard as statement_dashboard

CSS='''*{box-sizing:border-box}body{margin:0;background:#f3f7f8;color:#18343d;font:15px system-ui,sans-serif}header{background:#143c4b;color:white;padding:18px 5%;display:flex;justify-content:space-between;align-items:center}main{max-width:1180px;margin:24px auto;padding:0 18px}section{background:white;border:1px solid #d7e3e7;border-radius:12px;padding:22px;margin:16px 0}h1,h2,h3{margin:0 0 12px}h1{font-size:26px}h2{font-size:19px}p{line-height:1.5}small,.muted{color:#526b74}header small{color:#d4e5e7}input,select,textarea{display:block;width:100%;max-width:100%;border:1px solid #a8bec6;border-radius:6px;padding:9px;font:inherit;margin:6px 0 14px;background:white}textarea{font-family:monospace;min-height:110px}button,.btn{background:#087e82;color:white;border:0;border-radius:6px;padding:9px 16px;font:inherit;font-weight:600;cursor:pointer;text-decoration:none;display:inline-block;margin:3px 5px 3px 0}.secondary{background:#445e69}.danger{background:#a33b37}a{color:#09696d}header a{color:white}table{border-collapse:collapse;width:100%;font-size:13px}td,th{text-align:left;padding:9px;border-bottom:1px solid #dce5e8;overflow-wrap:anywhere}th{background:#eef5f5}.scroll{overflow-x:auto}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}.metric{background:#eaf4f3;border-radius:8px;padding:14px}.metric strong{display:block;font-size:24px;margin-top:5px}.warn{background:#fff4db;padding:12px;border-left:4px solid #a66d12}.negative{color:#a33b37}.positive{color:#087e82}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px;background:#f0f5f6;padding:14px;border-radius:6px}.bar{height:12px;background:#e3ebee;border-radius:6px;overflow:hidden}.fill{height:100%;background:#087e82}.bad{background:#a33b37}nav{display:flex;flex-wrap:wrap;gap:12px;margin-bottom:12px}label{font-weight:600}'''
def esc(x):return html.escape(str(x),quote=True)
def page(title,body,identity=None):
    who='' if not identity else f"<small>{esc(identity['username'])} · {esc(identity['tenant'])}/{esc(identity['project'])} · {esc(identity['role'])}</small>"
    return HTMLResponse(f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{esc(title)} | PEMZI</title><style>{CSS}</style><header><b>PEMZI / CFO AI</b>{who}</header><main><p class="warn">Local pilot — synthetic or properly de-identified data only. No public deployment or real client data authorization.</p>{body}</main></html>')
def table(rows,fields):
    return '<div class="scroll"><table><thead><tr>'+''.join(f'<th>{esc(x)}</th>' for x in fields)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{esc(r.get(k,""))}</td>' for k in fields)+'</tr>' for r in rows)+'</tbody></table></div>'
def pre(obj):return '<pre>'+esc(json.dumps(obj,indent=2,ensure_ascii=False))+'</pre>'
def hidden(name,value):return f'<input type="hidden" name="{esc(name)}" value="{esc(value)}">'
def form(action,csrf,content,button,extra='',cls=''):
    return f'<form method="post" action="{action}" {extra}>{hidden("csrf",csrf)}{content}<button class="{cls}" type="submit">{esc(button)}</button></form>'
def select(name,values):return f'<select name="{name}">'+''.join(f'<option value="{esc(v)}">{esc(v)}</option>' for v in values)+'</select>'
def metric(k,v):return f'<div class="metric"><small>{esc(k)}</small><strong>{esc(v)}</strong></div>'
def money(v):return f'{float(v):,.2f}'
def finance_view(a):
    t=a['total']; cards=''.join(metric(k,money(t[v])) for k,v in [('Revenue (₦m)','revenue'),('Operating profit (₦m)','operating_profit'),('Budget profit (₦m)','budget_profit'),('Profit variance (₦m)','profit_variance')]); cards+=metric('Operating margin',t['operating_margin_pct']+'%' if t['operating_margin_pct'] is not None else 'N/A')
    m=max(1,*[abs(float(r['profit_variance'])) for r in a['monthly']]); bars=''.join(f'<p>{esc(r["period"])} · <b>{money(r["profit_variance"])}</b> ₦m</p><div class="bar"><div class="fill {"bad" if float(r["profit_variance"])<0 else ""}" style="width:{abs(float(r["profit_variance"]))/m*100:.3f}%"></div></div>' for r in a['monthly'])
    return '<div class="grid">'+cards+'</div><h3>Monthly profit variance (F+ / U−)</h3>'+bars+table(a['monthly'],['period','revenue','expense','operating_profit','budget_profit','profit_variance','operating_margin_pct'])+'<h3>Management observations</h3>'+''.join('<p>'+esc(x)+'</p>' for x in a['observations']+a['limitations'])

class BrowserBoundary:
    """Pure ASGI boundary: exact Origin, bounded body, headers on normal responses."""
    def __init__(self,app,origin): self.app=app; self.origin=origin
    async def __call__(self,scope,receive,send):
        if scope['type']!='http': return await self.app(scope,receive,send)
        async def guarded_send(message):
            if message['type']=='http.response.start':
                from starlette.datastructures import MutableHeaders
                h=MutableHeaders(scope=message)
                h.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'same-origin','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"})
            await send(message)
        async def reject(code,text): await Response(text,code)(scope,receive,guarded_send)
        method=scope['method']; headers={k.lower():v for k,v in scope['headers']}
        if method not in ('GET','POST'): return await reject(405,'Method not allowed')
        if method=='POST':
            if headers.get(b'origin')!=self.origin.encode(): return await reject(403,'Request denied')
            try: size=int(headers.get(b'content-length',b'-1'))
            except ValueError: return await reject(400,'Request denied')
            limit=MAX_BATCH+65536 if scope['path'] in ('/documents/preview','/statements/preview') else MAX_REVIEW_BODY if scope['path']=='/statements/submit' else 400000
            if not 0<=size<=limit or b'transfer-encoding' in headers: return await reject(413,'Request too large or length missing')
            chunks=[]; received=0
            while True:
                message=await receive()
                if message['type']=='http.disconnect': return
                chunk=message.get('body',b''); received+=len(chunk)
                if received>limit: return await reject(413,'Request too large')
                chunks.append(chunk)
                if not message.get('more_body',False): break
            if received!=size: return await reject(400,'Invalid request length')
            delivered=False
            async def replay():
                nonlocal delivered
                if not delivered:
                    delivered=True;return {'type':'http.request','body':b''.join(chunks),'more_body':False}
                return await receive()
            return await self.app(scope,replay,guarded_send)
        return await self.app(scope,receive,guarded_send)

def create_app(g:Commercial,origin='http://127.0.0.1:8509'):
    if origin!='http://127.0.0.1:8509': raise ValueError('Only the documented loopback origin is supported')
    app=FastAPI(title='PEMZI CFO AI',docs_url=None,redoc_url=None,openapi_url=None)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1'])
    cookie='pemzi13_session'; login_cookie='pemzi13_login'
    def token(req):return req.cookies.get(cookie,'')
    def csrf(s):return hmac.new(g.mac,('PEMZI13-CSRF:'+s).encode(),hashlib.sha256).hexdigest()
    def redirect(path='/'):return RedirectResponse(path,303)
    app.add_middleware(BrowserBoundary,origin=origin)
    # Error responses deliberately do not expose raw parser exceptions or payloads.
    @app.exception_handler(Denied)
    async def denied(req,e): return HTMLResponse('<h1>Operation denied</h1><a href="/">Return</a>',403)
    @app.exception_handler(IntegrityError)
    async def integrity(req,e):return HTMLResponse('<h1>Integrity check failed</h1><p>Stop and contact the trusted operator.</p>',409)
    @app.exception_handler(DocumentError)
    async def document_invalid(req,e):
        response=page('Document review required','<section><h1>Document review required</h1><p>'+esc(str(e))+'</p><p><a href="/">Return and upload again</a></p></section>'); response.status_code=400; return response
    @app.exception_handler(ValueError)
    @app.exception_handler(csv.Error)
    async def invalid(req,e):return HTMLResponse('<h1>Invalid input</h1><p>Check the documented format, limits and allowed values.</p><a href="/">Return</a>',400)
    @app.exception_handler(Exception)
    async def failure(req,e):return HTMLResponse('<h1>Operation failed</h1><p>Inspect protected operator logs.</p>',500)
    async def fields(req,session=None):
        batch=req.url.path in ('/documents/preview','/statements/preview')
        f=await req.form(max_files=MAX_FILES if batch else 1,max_fields=12,max_part_size=FI_PROOF+1024 if req.url.path=='/statements/submit' else 120000)
        if any(len(f.getlist(k))!=1 for k in f if not(batch and k=='file')) or (batch and any(not isinstance(v,UploadFile) for v in f.getlist('file'))):
            await f.close();raise Denied('Duplicate or invalid form parameters')
        expected=csrf(session if session is not None else req.cookies.get(login_cookie,''))
        if not (session if session is not None else req.cookies.get(login_cookie,'')) or not isinstance(f.get('csrf'),str) or not hmac.compare_digest(f['csrf'],expected): raise Denied('CSRF invalid')
        return f
    @app.get('/')
    def home(req:Request):
        s=token(req)
        try:u=g.whoami(s)
        except Denied:
            nonce=secrets.token_urlsafe(32); r=page('Login','<section><h1>Sign in</h1>'+form('/login',csrf(nonce),'<label>Account<input name="username" required maxlength="40" autocomplete="username"></label><label>Password<input name="password" type="password" required maxlength="128" autocomplete="current-password"></label>','Sign in')+'</section>'); r.set_cookie(login_cookie,nonce,httponly=True,samesite='strict',max_age=300); r.delete_cookie(cookie); return r
        c=csrf(s); assets=g.list_assets(s); jobs=g.list_jobs(s); nav='<nav><a href="#portfolio">Financial records</a><a href="#knowledge">Knowledge</a><a href="#synthetic">AI demonstration</a><a href="#audit">Governance</a></nav>'
        body=nav+form('/logout',c,'','Sign out',cls='secondary')+'<section><h1>Financial operations dashboard</h1><div class="grid">'+metric('Scoped records',len(assets))+metric('Awaiting review',sum(r['status']=='PENDING' for r in assets))+metric('Approved financial reports',sum(r['kind'] in ('accounts','statements') and r['status']=='APPROVED' for r in assets))+metric('Synthetic agent runs',len(jobs))+'</div></section>'
        if u['role']=='analyst':
            body+='<section><h2>Submit management accounts</h2><p>NGN million; exact CSV header; 1–120 monthly records. Upload a CSV or paste text (not both).</p><a href="/sample">Download example CSV</a>'+form('/accounts',c,'<label>CSV file<input type="file" name="file" accept=".csv,text/csv"></label><label>Or paste CSV<textarea name="text" placeholder="period,revenue,expense,budget_revenue,budget_expense"></textarea></label><label><input type="checkbox" name="confirm" value="yes" style="width:auto;display:inline" required> I confirm the information is synthetic or properly de-identified.</label>','Calculate and submit for review',extra='enctype="multipart/form-data"')+'</section>'
            body+='<section><h2>Import financial documents</h2><p>PDF, XLSX, DOCX, PPTX, CSV, TSV, TXT and structured JSON. Legacy DOC requires operator-configured Antiword. Select 1–5 documents (4 MiB each, 16 MiB total). All files must use the same reporting unit and entity scope. Extract evidence locally, then review or transcribe monthly amounts. No automatic posting or missing-value estimation.</p>'+form('/documents/preview',c,'<label>Financial documents<input type="file" name="file" multiple required accept="'+','.join(FORMATS)+'"></label><label>Source units<select name="unit" required><option value="">Select explicitly</option><option>NGN</option><option>NGN thousands</option><option>NGN millions</option></select></label><label><input type="checkbox" name="confirm" value="yes" style="width:auto;display:inline" required> Synthetic or properly de-identified document; I am authorized to inspect it.</label>','Extract and review document',extra='enctype="multipart/form-data"')+'</section>'
            body+='<section><h2>Comprehensive financial intelligence — statements</h2><p>Import 1–5 same-entity documents with common units. XLSX/XLSM static cell extraction excludes controls and never runs formulas. Other formats use existing bounded extraction. Review the periods, account classifications, cached results and missing budgets; no automatic consolidation.</p>'+form('/statements/preview',c,'<label>Financial statement documents<input type="file" name="file" multiple required accept="'+','.join(FORMATS_FI)+'"></label><label>Source units'+select('unit',['','NGN','NGN thousands','NGN millions'])+'</label><label><input type="checkbox" name="confirm" value="yes" required style="width:auto;display:inline"> Authorized synthetic or properly de-identified documents; same entity, scope and reporting units. I retain all originals.</label>','Prepare and map financial statements',extra='enctype="multipart/form-data"')+'</section>'
            body+='<section><h2>Propose contextual memory</h2><p>30-day retention for recall. Presentation only; no authority or currency changes.</p>'+form('/preference',c,'<label>Preference'+select('pair',['report_audience:board','report_audience:executive','report_audience:analyst','response_style:concise','response_style:detailed'])+'</label>','Submit preference')+form('/forget',c,'<label><input type="checkbox" name="confirm" value="yes" required style="width:auto;display:inline"> Forget all my preference records (prior report snapshots remain).</label>','Forget preferences',cls='secondary')+'</section>'
        body+='<section id="portfolio"><h2>Scoped financial records, policies and memory</h2>'
        for a in assets:body+=f'<p><a href="/asset/{esc(a["id"])}">{esc(a["kind"])} · {esc(a["status"])} · {esc(a["id"][:12])}</a> <small>Owner: {esc(a["owner"])}</small></p>'
        if not assets:body+='<p>No records yet.</p>'
        body+='</section><section id="knowledge"><h2>Approved policy knowledge</h2>'
        if u['role']=='analyst':body+=form('/policy',c,'<label>Policy title<input name="title" required maxlength="80"></label><label>Reviewed text (synthetic/de-identified)<textarea name="text" required maxlength="12000"></textarea></label><label><input type="checkbox" name="confirm" value="yes" required style="width:auto;display:inline"> I confirm this is synthetic or properly de-identified.</label>','Submit policy for review')
        body+=form('/search',c,'<label>Question<input name="question" required maxlength="500"></label>','Search approved policies locally')+'</section><section id="synthetic"><h2>AI workflow demonstration</h2><p>Original STEP 8–12 source modules; bundled fictional accounts, policy and memory only. No network calls.</p>'
        if u['role']=='analyst':body+=form('/demo',c,'<label>Goal'+select('goal',['performance_review','board_report'])+'</label><label>Period'+select('period',['2026-10','2026-11','2026-12'])+'</label>','Run governed demo')
        for j in jobs:body+=f'<p><a href="/demo/{esc(j["id"])}">{esc(j["goal"])} · {esc(j["period"])} · {esc(j["status"])}</a></p>'
        body+='</section><section id="audit"><h2>Governance</h2><p>Server-enforced role and scope. Local operator controls account provisioning, emergency suspension and global audit verification.</p>'
        if u['role'] in ('reviewer','auditor'):body+=table(g.audit(s)[-100:],['seq','action','actor','status'])
        return page('Dashboard',body+'</section>',u)
    @app.post('/login')
    async def login(req:Request):
        f=await fields(req); s=await run_in_threadpool(g.login,f.get('username',''),f.get('password','')); r=redirect();r.set_cookie(cookie,s,httponly=True,samesite='strict',max_age=SESSION_SECONDS);r.delete_cookie(login_cookie);return r
    @app.post('/logout')
    async def logout(req:Request):
        s=token(req);await fields(req,s);await run_in_threadpool(g.logout,s);r=redirect();r.delete_cookie(cookie);return r
    @app.get('/sample')
    def sample(req:Request):
        g.whoami(token(req));return Response((ROOT/'samples'/'management_accounts.csv').read_bytes(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="management_accounts.csv"'})
    @app.post('/accounts')
    async def accounts(req:Request):
        s=token(req);g.whoami(s);f=await fields(req,s)
        if f.get('confirm')!='yes':raise Denied('Classification confirmation required')
        text=f.get('text','');file=f.get('file')
        if isinstance(file,UploadFile) and file.filename:
            if text.strip() or not file.filename.lower().endswith('.csv'):raise ValueError('Upload one CSV or paste text')
            text=(await file.read(100001)).decode('utf-8-sig');await file.close()
        aid=await run_in_threadpool(g.submit_accounts,s,text);return redirect('/asset/'+aid)
    @app.post('/documents/preview')
    async def document_preview(req:Request):
        s=token(req); u=g.whoami(s)
        if u['role']!='analyst':raise Denied('Analyst required')
        f=await fields(req,s)
        try:
            if f.get('confirm')!='yes':raise Denied('Classification confirmation required')
            uploads=f.getlist('file')
            if not 1<=len(uploads)<=MAX_FILES:raise DocumentError('Choose 1–5 financial documents.')
            files=[];total=0
            for file in uploads:
                if not isinstance(file,UploadFile) or not file.filename:raise DocumentError('Choose valid financial documents.')
                ext=Path(file.filename).suffix.lower()
                if ext not in FORMATS:raise DocumentError('Unsupported file type. Save as DOCX, XLSX, PPTX, text PDF, CSV or TXT.')
                raw=await file.read(MAX_FILE+1);total+=len(raw)
                if len(raw)>MAX_FILE or total>MAX_BATCH:raise DocumentError('Upload exceeds per-file or combined size limit.')
                files.append((raw,ext))
            payload,proof=await run_in_threadpool(g.preview_documents,s,files,f.get('unit',''))
        finally:await f.close()
        doc=payload['document']; evidence=[{'ID':r['id'],'Source location':r['locator'],'Extracted cells': ' | '.join(r['cells'])} for r in doc['evidence']]
        body='<section><a href="/">Cancel / dashboard</a><h1>Review extracted management accounts</h1><p class="warn">No financial record has been submitted. Review against the original document. Do not infer unavailable budget figures, use totals as months, or enter another currency. Preview expires in 15 minutes.</p><p>Format: '+esc(doc['format'])+' · Source units: '+esc(payload['unit'])+' · SHA-256: '+esc(doc['source_sha256'])+'</p><p>'+esc(payload['message'])+'</p>'+''.join('<p class="warn">'+esc(w)+'</p>' for w in doc['warnings'])+table(evidence,['ID','Source location','Extracted cells'])
        if doc['format']=='batch':
            body+='<h2>Source documents (upload order)</h2>'+table([{'Document':x['id'],'Format':x['format'],'SHA-256':x['source_sha256']} for x in doc['sources']],['Document','Format','SHA-256'])+'<p class="warn">Batch SHA-256 identifies the ordered source manifest, not an individual file. All source files must be retained for review. Do not add overlapping months or combine different entities.</p>'
        fields_html=hidden('proof',proof)+'<label>Normalized monthly CSV — NGN millions<textarea name="text" required maxlength="100000">'+esc(payload['proposed'])+'</textarea></label><p>Required columns: period,revenue,expense,budget_revenue,budget_expense. Each period must be YYYY-MM. Amounts must be nonnegative, at most four decimal places. Do not submit missing values as zero.</p><label>Evidence mapping — one line per period, YYYY-MM|E0001,E0002<textarea name="refs" required maxlength="20000">'+esc(payload['references'])+'</textarea></label><label>Reconciliation note (include corrections, unit conversion and accounting scope)<textarea name="note" required minlength="10" maxlength="1000"></textarea></label><label><input type="checkbox" name="confirm" value="yes" required style="width:auto;display:inline"> I compared all amounts, units and periods with the original and confirmed synthetic or properly de-identified data. I retain the original for independent review.</label>'
        body+=form('/documents/submit',csrf(s),fields_html,'Calculate and submit for independent review',extra='enctype="multipart/form-data"')+'</section>'
        return page('Document evidence',body,u)
    @app.post('/documents/submit')
    async def document_submit(req:Request):
        s=token(req); u=g.whoami(s)
        if u['role']!='analyst':raise Denied('Analyst required')
        f=await fields(req,s)
        try:
            if f.get('confirm')!='yes':raise Denied('Reconciliation confirmation required')
            aid=await run_in_threadpool(g.submit_document_accounts,s,f.get('proof'),f.get('text'),f.get('refs'),f.get('note'))
        finally:await f.close()
        return redirect('/asset/'+aid)
    def statement_review_page(u,s,p,proof,text,note='',analysis=None,error=None):
        content='<section><a href="/">Cancel / dashboard</a><h1>Review comprehensive financial statements</h1><p class="warn">No financial record submitted. Verify original sources, units, dates, accounting scope and cached values. Preview expires in 15 minutes. Missing data is not zero.</p><h3>Source manifest</h3>'+table(p['sources'],['id','format','source_sha256','formula_cells','cached_numeric','ignored_parts'])+''.join('<p class="warn">'+esc(w)+'</p>' for w in p['warnings'])
        if error:content+='<p class="warn">'+esc(error)+'</p>'
        if analysis is not None:content+=statement_dashboard({'analysis':analysis},full=True)
        content+='<h3>Map financial statement line items</h3><p>Edit one row per metric and period. Use a cell reference shown below, not a typed financial amount. Dates YYYY-MM-DD; SFP start=end; PL/CF use exact inclusive flow dates. Sign 1 retains source sign; -1 reverses it explicitly. Do not combine monthly and cumulative periods, or subtotals with their details. Leave unsupported metrics unmapped.</p><details><summary>Allowed statement and metric codes</summary>'+table([{'Statement':st,'Code':k,'Meaning':v} for st,items in METRICS.items() for k,v in items.items()],['Statement','Code','Meaning'])+'</details>'
        content+=form('/statements/submit',csrf(s),hidden('proof',proof)+'<label>Mapping CSV<textarea name="mapping" required maxlength="100000" style="min-height:260px">'+esc(text)+'</textarea></label><label>Reconciliation note (scope, units, signs, selected revisions and omissions)<textarea name="note" required minlength="10" maxlength="1000">'+esc(note)+'</textarea></label><label><input type="checkbox" name="confirm" value="yes" required style="width:auto;display:inline"> I verified every selected source value, date, unit and classification. Data is authorized and synthetic/de-identified.</label><button class="secondary" name="intent" value="review" type="submit">Recalculate review only</button>','Submit financial statements for independent review',extra='enctype="multipart/form-data"')
        content+='<h3>Original static evidence — source coordinates and hierarchy</h3><p>Cached = stored formula result, not recalculated. The original label column indicates indentation; exact source cell references are listed for every numeric cell. Hidden sheet evidence is marked.</p>'+table([{'Source':r['source'],'Sheet / section':r['sheet']+(' (hidden)' if r['hidden'] else ''),'Row':r['row'],'Account path (proposed)': ' / '.join(r.get('account_path',[]))+' ['+r.get('row_role','unclassified')+']','Cells / reference': ' | '.join(f'{r["id"]}:{col} [{kind}] {v}' for col,v,kind in r['cells'])} for r in p['evidence']],['Source','Sheet / section','Row','Account path (proposed)','Cells / reference'])+'</section>'
        return page('Statement review',content,u)
    @app.post('/statements/preview')
    async def statements_preview(req:Request):
        s=token(req);u=g.whoami(s)
        if u['role']!='analyst':raise Denied('Analyst required')
        f=await fields(req,s)
        try:
            if f.get('confirm')!='yes':raise Denied('Classification confirmation required')
            uploads=f.getlist('file');files=[];total=0
            if not 1<=len(uploads)<=MAX_FILES:raise DocumentError('Choose 1–5 documents.')
            for file in uploads:
                if not isinstance(file,UploadFile) or not file.filename:raise DocumentError('Choose valid documents.')
                ext=Path(file.filename).suffix.lower();raw=await file.read(MAX_FILE+1);total+=len(raw)
                if ext not in FORMATS_FI or len(raw)>MAX_FILE or total>MAX_BATCH:raise DocumentError('Unsupported type or file limits.')
                files.append((raw,ext))
            p,proof=await run_in_threadpool(g.preview_statements,s,files,f.get('unit',''))
        finally:await f.close()
        try:a=evaluate_fi(p,canonical_records(map_records(p,p['proposal'],'Unapproved automatic mapping preview.')));error=None
        except (DocumentError,csv.Error) as e:a=None;error=str(e)
        return statement_review_page(u,s,p,proof,p['proposal'],analysis=a,error=error)
    @app.post('/statements/submit')
    async def statements_submit(req:Request):
        s=token(req);u=g.whoami(s)
        if u['role']!='analyst':raise Denied('Analyst required')
        f=await fields(req,s)
        try:
            if f.get('confirm')!='yes':raise Denied('Reconciliation confirmation required')
            proof=f.get('proof');text=f.get('mapping');note=f.get('note');intent=f.get('intent','submit')
            if intent not in ('review','submit'):raise Denied('Invalid statement action')
            p,a=await run_in_threadpool(g.review_statements,s,proof,text,note)
            if intent=='review' or any(x['status']=='FAIL' for x in a['checks']):return statement_review_page(u,s,p,proof,text,note,a,error='Known reconciliation failures block submission.' if any(x['status']=='FAIL' for x in a['checks']) else None)
            aid=await run_in_threadpool(g.submit_statements,s,proof,text,note)
        finally:await f.close()
        return redirect('/asset/'+aid)
    @app.post('/policy')
    async def policy(req:Request):
        s=token(req);f=await fields(req,s)
        if f.get('confirm')!='yes':raise Denied('Classification confirmation required')
        aid=await run_in_threadpool(g.submit_policy,s,f.get('title'),f.get('text'));return redirect('/asset/'+aid)
    @app.post('/preference')
    async def preference(req:Request):
        s=token(req);f=await fields(req,s);k,v=f.get('pair','').split(':');aid=await run_in_threadpool(g.submit_preference,s,k,v);return redirect('/asset/'+aid)
    @app.post('/forget')
    async def forget(req:Request):
        s=token(req);f=await fields(req,s)
        if f.get('confirm')!='yes':raise Denied('Confirmation required')
        await run_in_threadpool(g.forget_preferences,s);return redirect()
    @app.post('/search')
    async def search(req:Request):
        s=token(req);f=await fields(req,s);result=await run_in_threadpool(g.search_policy,s,f.get('question'));return page('Policy evidence','<section><a href="/">Dashboard</a><h1>Policy evidence</h1>'+pre(result)+'</section>',g.whoami(s))
    @app.get('/asset/{aid}')
    def asset(req:Request,aid:str):
        s=token(req);u=g.whoami(s);r=g.get_asset(s,aid);c=csrf(s);d=r['data'];body='<section><a href="/">Dashboard</a><h1>'+esc(r['kind'])+' · '+esc(r['status'])+'</h1><p>Case: '+esc(aid)+'<br>Fingerprint: '+esc(r['fp'])+'</p>'
        if r['kind']=='statements':
            body+=statement_dashboard(d)+'<h3>Statement provenance and analyst attestation</h3><p class="warn">Compare mapped amounts, signs, periods and cached results to retained originals. A partial report is not a complete set of financial statements.</p>'+pre({k:v for k,v in d['statement_provenance'].items() if k not in ('evidence','proposal')})+'<details><summary>Retained source evidence</summary>'+pre(d['statement_provenance']['evidence'])+'</details>'
        else:body+=finance_view(d['analysis'])+'<h3>Source and contextual metadata</h3>'+pre({'input_sha256':d['input_sha256'],'preferences':d.get('preferences',{})}) if r['kind']=='accounts' else pre(d)
        if r['kind']=='accounts' and 'document_provenance' in d:
            body+='<h3>Document provenance and analyst reconciliation</h3><p class="warn">Compare all figures against the retained original (verify SHA-256). Extracted evidence and analyst attestation are not independent assurance.</p>'+pre(d['document_provenance'])
        if u['role']=='reviewer' and r['status']=='PENDING':body+=form('/decide/'+aid,c,hidden('fp',r['fp'])+'<label><input type="checkbox" name="confirm" value="yes" required style="width:auto;display:inline"> I reviewed the exact snapshot and limitations.</label>'+select('decision',['reject','approve']),'Record decision')
        if u['role']=='reviewer' and r['kind']=='policy' and r['status']=='ACTIVE':body+=form('/retire/'+aid,c,'','Retire policy',cls='secondary')
        if r['kind'] in ('accounts','statements') and r['status']=='APPROVED':
            body+='<h2>Approved internal draft exports</h2>'+pre(d.get('review',{}))+''.join(form(f'/export/{aid}/{fmt}',c,'','Download '+fmt.upper()) for fmt in ('xlsx','docx','pdf','json'))
        return page('Record',body+'</section>',u)
    @app.post('/decide/{aid}')
    async def decide(req:Request,aid:str):
        s=token(req);f=await fields(req,s)
        if f.get('confirm')!='yes' or f.get('decision') not in ('approve','reject'):raise Denied('Explicit review required')
        await run_in_threadpool(g.decide_asset,s,aid,f.get('fp'),f['decision']=='approve');return redirect('/asset/'+aid)
    @app.post('/retire/{aid}')
    async def retire(req:Request,aid:str):
        s=token(req);await fields(req,s);await run_in_threadpool(g.retire_policy,s,aid);return redirect('/asset/'+aid)
    @app.post('/export/{aid}/{fmt}')
    async def export(req:Request,aid:str,fmt:str):
        s=token(req);await fields(req,s);raw,mime=await run_in_threadpool(g.export,s,aid,fmt);return Response(raw,media_type=mime,headers={'Content-Disposition':f'attachment; filename="PEMZI-{aid}.{fmt}"'})
    @app.post('/demo')
    async def demo(req:Request):
        s=token(req);f=await fields(req,s);jid=await run_in_threadpool(g.submit,s,f.get('goal'),f.get('period'));return redirect('/demo/'+jid)
    @app.get('/demo/{jid}')
    def demo_detail(req:Request,jid:str):
        s=token(req);u=g.whoami(s);r=g.get(s,jid);body='<section><a href="/">Dashboard</a><h1>Synthetic agent result</h1>'+pre(r)
        if u['role']=='reviewer' and r['status']=='WAITING_APPROVAL':body+=form('/demo-decide/'+jid,csrf(s),hidden('fp',r['fp'])+'<label><input type="checkbox" name="confirm" value="yes" required style="width:auto;display:inline"> I reviewed this exact request.</label>'+select('decision',['reject','approve']),'Record decision')
        return page('Synthetic agent',body+'</section>',u)
    @app.post('/demo-decide/{jid}')
    async def demo_decide(req:Request,jid:str):
        s=token(req);f=await fields(req,s)
        if f.get('confirm')!='yes' or f.get('decision') not in ('approve','reject'):raise Denied('Explicit review required')
        await run_in_threadpool(g.decide,s,jid,f.get('fp'),f['decision']=='approve');return redirect('/demo/'+jid)
    return app
