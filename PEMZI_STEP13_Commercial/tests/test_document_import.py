"""Synthetic extraction and existing gateway integration; no working database."""
import html, io, json, os, re, zipfile
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from pemzi_commercial.documents import extract,parse_isolated,suggest,reconcile,DocumentError,MAX_FILE,MAX_EVIDENCE
from pemzi_commercial.finance import parse_csv,analyze
from pemzi_commercial.core import Commercial,Denied
from pemzi_commercial.web import create_app

ROOT=Path(__file__).resolve().parents[1]; FIX=ROOT/'samples'/'document_import'; CSV=(FIX/'management.csv').read_text(); PW='synthetic-test-password-42'; ORIGIN='http://127.0.0.1:8509'; HEAD={'Origin':ORIGIN}; NOTE='Compared all amounts against the original source; NGN millions.'

@pytest.mark.parametrize('ext',['.csv','.tsv','.txt','.json','.xlsx','.docx','.pptx','.pdf'])
def test_real_formats(ext):
    d=parse_isolated((FIX/('management'+ext)).read_bytes(),ext)
    proposed,refs,message=suggest(d,'NGN millions')
    assert parse_csv(proposed)==parse_csv(CSV)
    assert len(refs.splitlines())==3 and len(d['source_sha256'])==64
    assert analyze(parse_csv(proposed))['total']['profit_variance']=='-50.0000'

@pytest.mark.skipif(not os.getenv('PEMZI_ANTIWORD_EXE'),reason='Optional trusted legacy DOC parser not configured')
def test_legacy_doc_enabled():
    d=parse_isolated((FIX/'management.doc').read_bytes(),'.doc');p,_,_=suggest(d,'NGN millions');assert parse_csv(p)==parse_csv(CSV)

def test_legacy_doc_disabled(monkeypatch):
    monkeypatch.delenv('PEMZI_ANTIWORD_EXE',raising=False)
    with pytest.raises(DocumentError,match='Antiword'):parse_isolated((FIX/'management.doc').read_bytes(),'.doc')

def test_transposed_and_units():
    raw=b'Metric|2026-10|2026-11\nRevenue|500000|540000\nOperating expenses|400000|420000\nBudget revenue|480000|550000\nBudget expenses|390000|410000\n'
    p,refs,_=suggest(extract(raw,'.txt'),'NGN thousands');assert parse_csv(p)==parse_csv(CSV)[:2];assert len(refs.splitlines())==2

@pytest.mark.parametrize('body',[b'period,revenue,expense\n2026-10,5,4',b'period,revenue,expense,budget_revenue,budget_expense\n2026-10,5,4,4,3\n2026-10,6,4,4,3',b'period,revenue,expense,budget_revenue,budget_expense\n2026-10,=1+1,4,4,3',b'period,revenue,expense,budget_revenue,budget_expense\n2026-10,-5,4,4,3',b'period,revenue,expense,budget_revenue,budget_expense\n2026-10,5,4,4,3\nTOTAL,5,4,4,3',b'period,revenue,expense,budget_revenue,budget_expense\n2026-10,0.000001,4,4,3'])
def test_no_unsafe_automatic_mapping(body):
    proposed,refs,_=suggest(extract(body,'.csv'),'NGN millions');assert proposed==CSV.splitlines()[0]+'\n' and not refs

def test_formula_never_evaluated():
    from openpyxl import Workbook
    w=Workbook();s=w.active;s.append(CSV.splitlines()[0].split(','));s.append(['2026-10','=500',400,480,390]);b=io.BytesIO();w.save(b)
    d=extract(b.getvalue(),'.xlsx');assert '=500' in d['evidence'][1]['cells'];assert not suggest(d,'NGN millions')[1]

def test_duplicate_tables_block_prefill():
    from openpyxl import Workbook
    w=Workbook();s=w.active;t=w.create_sheet('Other')
    for sheet in (s,t):
        for row in CSV.splitlines():sheet.append(row.split(','))
    b=io.BytesIO();w.save(b);assert not suggest(extract(b.getvalue(),'.xlsx'),'NGN millions')[1]

@pytest.mark.parametrize('ext,raw',[('.xlsx',b'not a zip'),('.pdf',b'not a pdf'),('.exe',b'MZ'),('.json',b'[{"period":"x","period":"y"}]'),('.txt',b'\x00binary')])
def test_bad_format(ext,raw):
    with pytest.raises(DocumentError):parse_isolated(raw,ext)

def test_oversize():
    with pytest.raises(DocumentError):parse_isolated(b'a'*(MAX_FILE+1),'.txt')

def test_evidence_limit():
    with pytest.raises(DocumentError):extract(('x'*100+'\n').encode()*1000,'.txt')

def test_office_active_content_denied():
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:z.writestr('word/vbaProject.bin',b'fake');z.writestr('[Content_Types].xml','<Types/>');z.writestr('word/document.xml','<doc/>')
    with pytest.raises(DocumentError):parse_isolated(b.getvalue(),'.docx')

def test_external_relationship_denied():
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:z.writestr('[Content_Types].xml','<Types/>');z.writestr('word/document.xml','<doc/>');z.writestr('word/_rels/document.xml.rels','<Relationships><Relationship TargetMode="External" Target="https://example.com"/></Relationships>')
    with pytest.raises(DocumentError):parse_isolated(b.getvalue(),'.docx')

def test_blank_pdf():
    from pypdf import PdfWriter
    w=PdfWriter();w.add_blank_page(width=100,height=100);b=io.BytesIO();w.write(b)
    with pytest.raises(DocumentError,match='No extractable'):parse_isolated(b.getvalue(),'.pdf')

@pytest.fixture
def gw(tmp_path):
    g=Commercial(tmp_path,os.urandom(32));users=[('analyst_a','DEMO_A','CFO','analyst'),('reviewer_a','DEMO_A','CFO','reviewer'),('analyst_b','DEMO_B','CFO','analyst')]
    for u in users:g.provision(*u,PW)
    return g,{u[0]:g.login(u[0],PW) for u in users}

def preview(g,t,ext='.xlsx'):
    return g.preview_document(t,(FIX/('management'+ext)).read_bytes(),ext,'NGN millions')

def test_gateway_document_approval(gw):
    g,t=gw;s=t['analyst_a'];p,proof=preview(g,s);assert g.list_assets(s)==[]
    aid=g.submit_document_accounts(s,proof,p['proposed'],p['references'],NOTE);r=g.get_asset(s,aid)
    assert r['status']=='PENDING' and r['data']['document_provenance']['source_sha256']==p['document']['source_sha256']
    assert r['data']['analysis']['total']['operating_profit']=='350.0000'
    with pytest.raises(Denied):g.export(s,aid,'pdf')
    with pytest.raises(Denied):g.get_asset(t['analyst_b'],aid)
    assert g.decide_asset(t['reviewer_a'],aid,r['fp'],True)=='APPROVED'
    for fmt in ('xlsx','docx','pdf','json'):
        raw,_=g.export(s,aid,fmt);assert raw
        if fmt=='json':assert json.loads(raw)['data']['document_provenance']['mapping']
    with g.db() as db:assert b'Compared all amounts' not in db.execute('SELECT payload FROM assets WHERE id=?',(aid,)).fetchone()[0]
    assert g.verify_audit()['seq']>0

def test_proof_cross_session_tamper_expiry(gw):
    g,t=gw;s=t['analyst_a'];p,proof=preview(g,s)
    for session,code in [(t['analyst_b'],proof),(s,('A' if proof[0]!='A' else 'B')+proof[1:])]:
        with pytest.raises(Denied):reconcile(g,session,code,p['proposed'],p['references'],NOTE)
    old=g.clock();g.clock=lambda:old+901
    with pytest.raises(Denied):reconcile(g,s,proof,p['proposed'],p['references'],NOTE)

def test_evidence_mapping_and_role(gw):
    g,t=gw;s=t['analyst_a'];p,proof=preview(g,s)
    for refs in ('','2026-10|E9999',p['references'].replace('E0001','E9999')):
        with pytest.raises(DocumentError):g.submit_document_accounts(s,proof,p['proposed'],refs,NOTE)
    with pytest.raises(DocumentError):g.submit_document_accounts(s,proof,p['proposed'],p['references'],'short')
    with pytest.raises(Denied):preview(g,t['reviewer_a'])
    g.set_halt('DEMO_A','CFO',True)
    with pytest.raises(Denied):g.submit_document_accounts(s,proof,p['proposed'],p['references'],NOTE)

def test_manual_transcription_recorded(gw):
    g,t=gw;s=t['analyst_a'];raw=b'October 2026 revenue 500 and expenses 400; budgets 480 and 390.';p,proof=g.preview_document(s,raw,'.txt','NGN millions');assert not p['references']
    aid=g.submit_document_accounts(s,proof,CSV.splitlines()[0]+'\n2026-10,500,400,480,390\n','2026-10|E0001',NOTE)
    assert g.get_asset(s,aid)['data']['document_provenance']['edited']

def get_csrf(c,path='/'):
    return re.search(r'name="csrf" value="([^"]+)"',c.get(path).text)[1]
def browser(g,name):
    c=TestClient(create_app(g),base_url=ORIGIN,raise_server_exceptions=False)
    r=c.post('/login',headers=HEAD,data={'csrf':get_csrf(c),'username':name,'password':PW});assert r.status_code==200
    return c

def test_http_full_workflow(gw):
    g,_=gw;c=browser(g,'analyst_a');cf=get_csrf(c)
    fields={'csrf':cf,'confirm':'yes','unit':'NGN millions'};files={'file':('sample.pptx',(FIX/'management.pptx').read_bytes())}
    assert c.post('/documents/preview',data=fields,files=files).status_code==403
    r=c.post('/documents/preview',headers=HEAD,data=fields,files=files);assert r.status_code==200,r.text[:500]
    assert 'Review extracted management accounts' in r.text
    proof=re.search(r'name="proof" value="([^"]+)"',r.text)[1]
    text=html.unescape(re.search(r'<textarea name="text"[^>]*>(.*?)</textarea>',r.text,re.S)[1]);refs=html.unescape(re.search(r'<textarea name="refs"[^>]*>(.*?)</textarea>',r.text,re.S)[1])
    fields={'csrf':cf,'proof':proof,'text':text,'refs':refs,'note':NOTE,'confirm':'yes'}
    r=c.post('/documents/submit',headers=HEAD,files={k:(None,v) for k,v in fields.items()});assert r.status_code==200,r.text[:500];assert 'Document provenance' in r.text and '350.00' in r.text
    aid=r.url.path.split('/')[-1];assert c.post('/export/'+aid+'/json',headers=HEAD,data={'csrf':get_csrf(c)}).status_code==403
    reviewer=browser(g,'reviewer_a');rr=reviewer.get('/asset/'+aid);fp=re.search(r'name="fp" value="([^"]+)"',rr.text)[1]
    r=reviewer.post('/decide/'+aid,headers=HEAD,data={'csrf':get_csrf(reviewer,'/asset/'+aid),'fp':fp,'decision':'approve','confirm':'yes'});assert r.status_code==200
    r=reviewer.post('/export/'+aid+'/json',headers=HEAD,data={'csrf':get_csrf(reviewer)});assert r.status_code==200 and r.json()['data']['document_provenance']['format']=='.pptx'

def test_http_preview_escaped(gw):
    g,_=gw;c=browser(g,'analyst_a');r=c.post('/documents/preview',headers=HEAD,data={'csrf':get_csrf(c),'confirm':'yes','unit':'NGN millions'},files={'file':('a.txt',b'<script>alert(1)</script>')});assert r.status_code==200 and '&lt;script&gt;' in r.text and '<script>alert(1)</script>' not in r.text
