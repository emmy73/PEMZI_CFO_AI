"""Fictional data only. Static workbook and governed financial statement tests."""
import base64,csv,io,json,os,re,html,zipfile
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from pemzi_commercial.statement_static import read_static
from pemzi_commercial.statements import prepare,analyze,map_records,proposal_csv,DocumentError,MAX_FILES
from pemzi_commercial.core import Commercial,Denied
from pemzi_commercial.web import create_app
FIX=Path(__file__).resolve().parents[1]/'samples'/'statement_intelligence'
BOOK=(FIX/'fictional_ctn_structure.xlsx').read_bytes();CF=(FIX/'fictional_statement_cashflow.csv').read_bytes()
NOTE='Synthetic amounts, period, entity, signs and source units independently checked.'
PW='synthetic-password-2027';ORIGIN='http://127.0.0.1:8509';HEAD={'Origin':ORIGIN}
HEADER='statement,start,end,metric,amount\n'
def edit(raw,name,content):
    b=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as z,zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as out:
        for i in z.infolist():
            if i.filename!=name:out.writestr(i,z.read(i))
        out.writestr(name,content)
    return b.getvalue()
def prepared(files=None,unit='NGN millions'):return prepare(files or [(BOOK,'.xlsx'),(CF,'.csv')],unit)
def mapped(p):return map_records(p,p['proposal'],NOTE)
def metrics(a,end='2027-07-31'):return {r['metric']:r['value'] for r in a['ratios'] if r['end']==end}
def data(text):return [( (HEADER+text).encode(),'.csv')]
def test_static_cache_activex():
    d=read_static(BOOK,'.xlsx');assert d['formula_cells']==d['cached_numeric']==9;assert any('active/linked' in x for x in d['warnings']);assert any(c[2]=='cached' for r in d['rows'] for c in r['cells'])
def test_macro_enabled():
    with zipfile.ZipFile(io.BytesIO(BOOK)) as z:ct=z.read('[Content_Types].xml').replace(b'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml',b'application/vnd.ms-excel.sheet.macroEnabled.main+xml')
    raw=edit(edit(BOOK,'[Content_Types].xml',ct),'xl/vbaProject.bin',b'inert placeholder');assert len(mapped(prepared([(raw,'.xlsm')])))==42
    with pytest.raises(DocumentError):read_static(raw,'.xlsx')
@pytest.mark.parametrize('name,content',[('../unsafe',b'x'),('xl/worksheets/sheet1.xml',b'<!DOCTYPE a [<!ENTITY x "a">]><a>&x;</a>'),('xl/_rels/workbook.xml.rels',b'<bad/>')])
def test_invalid_static(name,content):
    with pytest.raises(DocumentError):read_static(edit(BOOK,name,content),'.xlsx')
def test_does_not_read_active_parts(monkeypatch):
    orig=zipfile.ZipFile.read
    def guarded(self,name,*a,**kw):
        n=name.filename if hasattr(name,'filename') else name;assert 'activex' not in n.casefold() and 'vbaproject' not in n.casefold();return orig(self,name,*a,**kw)
    monkeypatch.setattr(zipfile.ZipFile,'read',guarded);read_static(BOOK,'.xlsx')
def test_missing_cache():
    import xml.etree.ElementTree as ET
    with zipfile.ZipFile(io.BytesIO(BOOK)) as z:root=ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
    ns='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}';c=next(x for x in root.iter(ns+'c') if x.find(ns+'f') is not None);c.remove(c.find(ns+'v'))
    d=read_static(edit(BOOK,'xl/worksheets/sheet1.xml',ET.tostring(root)),'.xlsx');assert d['cached_numeric']==8;assert any(x[2]=='unavailable' for r in d['rows'] for x in r['cells'])
def test_ctn_shape():
    p=prepared();r=mapped(p);assert len(r)==50;assert {x['statement'] for x in r}=={'PL','SFP','CF'};assert len(p['sources'])==2;assert not any(x['status']=='FAIL' for x in analyze(r)['checks']);assert any('matching repeated' in x for x in p['warnings'])
def test_reference_ratios():
    m=metrics(analyze(mapped(prepared())));expected={'Current ratio':'2.954545','Quick ratio (CA less inventory)':'2.454545','Working capital':'86.000000','Reported net margin':'0.216667','DuPont ROE':'0.195489','ROE (period, average equity)':'0.195489','Beaver: cash flow proxy / total liabilities':'0.340426','Free cash flow (CFO less capex)':'20.000000','Net income variance':'2.000000','Revenue variance':'5.000000','Operating profit variance':None,'Cash conversion cycle (proxy)':'10.001190'}
    for k,v in expected.items():assert m[k]==v,(k,m[k],v)
def test_missing_budgets_and_statements():
    a=analyze(mapped(prepared(data('PL,2027-07-01,2027-07-31,revenue,100\nPL,2027-07-01,2027-07-31,net_income,20\n'))));m=metrics(a);assert m['Revenue variance'] is None and m['DuPont ROE'] is None;assert any('budget not supplied' in x for x in a['observations']);assert any('Cash-flow statement not supplied' in x for x in a['observations'])
@pytest.mark.parametrize('den',[0,-10])
def test_invalid_ratio_denominator(den):
    a=analyze(mapped(prepared(data(f'SFP,2027-07-31,2027-07-31,current_assets,100\nSFP,2027-07-31,2027-07-31,current_liabilities,{den}\n'))));assert metrics(a)['Current ratio'] is None

def test_conflicting_values_not_summed():
    a=(HEADER+'PL,2027-07-01,2027-07-31,revenue,100\n').encode();p=prepared([(a,'.csv'),(a.replace(b',100',b',101'),'.csv')]);assert len(p['proposal'].splitlines())==1;assert any('conflicting' in x for x in p['warnings'])
def test_overlap_blocked():
    p=prepared(data('PL,2027-07-01,2027-07-31,revenue,100\nPL,2027-01-01,2027-07-31,net_income,200\n'));assert len(p['proposal'].splitlines())==1
    with pytest.raises(DocumentError,match='Overlapping'):map_records(p,'statement,start,end,metric,ref,sign\nPL,2027-07-01,2027-07-31,revenue,E00002:5,1\nPL,2027-01-01,2027-07-31,net_income,E00003:5,1\n',NOTE)
@pytest.mark.parametrize('case',['unknown_ref','duplicate_metric','same_ref','wrong_sign','bad_date','non_numeric'])
def test_mapping_validation(case):
    p=prepared();r=list(csv.DictReader(io.StringIO(p['proposal'])));row=r[0].copy()
    if case=='unknown_ref':r[0]['ref']='E99999:99'
    elif case=='duplicate_metric':r.append(row)
    elif case=='same_ref':r[1]['ref']=row['ref']
    elif case=='wrong_sign':r[0]['sign']='0'
    elif case=='bad_date':r[0]['start']='2027-02-31'
    elif case=='non_numeric':r[0]['ref']='E00001:8'
    with pytest.raises(DocumentError):map_records(p,proposal_csv(r),NOTE)
def test_unit_conversion():assert mapped(prepared(data('PL,2027-07-01,2027-07-31,revenue,1250000\n'),'NGN'))[0]['amount']=='1.250000'
@pytest.mark.parametrize('case',['duplicate','too_many','unknown_unit','malformed'])
def test_batch_invalid(case):
    files=[(BOOK,'.xlsx')];unit='NGN millions'
    if case=='duplicate':files*=2
    elif case=='too_many':files*=MAX_FILES+1
    elif case=='unknown_unit':unit='USD'
    elif case=='malformed':files.append((b'not zip','.xlsx'))
    with pytest.raises(DocumentError):prepare(files,unit)
@pytest.fixture
def gateway(tmp_path):
    g=Commercial(tmp_path,os.urandom(32))
    for name,tenant,role in [('analyst_a','DEMO_A','analyst'),('reviewer_a','DEMO_A','reviewer'),('analyst_b','DEMO_B','analyst')]:g.provision(name,tenant,'CFO',role,PW)
    return g
def test_gateway_approval_exports(gateway):
    g=gateway;a=g.login('analyst_a',PW);r=g.login('reviewer_a',PW);b=g.login('analyst_b',PW);p,proof=g.preview_statements(a,[(BOOK,'.xlsx'),(CF,'.csv')],'NGN millions');assert not g.list_assets(a)
    with pytest.raises(Denied):g.submit_statements(b,proof,p['proposal'],NOTE)
    with pytest.raises(Denied):g.preview_statements(r,[(BOOK,'.xlsx')],'NGN millions')
    aid=g.submit_statements(a,proof,p['proposal'],NOTE);asset=g.get_asset(a,aid);assert asset['status']=='PENDING'
    with pytest.raises(Denied):g.export(a,aid,'json')
    with pytest.raises(Denied):g.get_asset(b,aid)
    with pytest.raises(Denied):g.decide_asset(a,aid,asset['fp'],True)
    assert g.decide_asset(r,aid,asset['fp'],True)=='APPROVED'
    for fmt in ('xlsx','docx','pdf','json'):
        raw,mime=g.export(a,aid,fmt);assert len(raw)>100
        if fmt=='json':assert len(json.loads(raw)['data']['statement_provenance']['sources'])==2
        if fmt=='pdf':assert raw.startswith(b'%PDF')
    with pytest.raises(Denied):g.submit_statements(a,proof,p['proposal'],NOTE)
    assert g.verify_audit()['seq']>0
def test_reconciliation_blocks(gateway):
    a=gateway.login('analyst_a',PW);p,proof=gateway.preview_statements(a,data('SFP,2027-07-31,2027-07-31,assets,100\nSFP,2027-07-31,2027-07-31,liabilities,40\nSFP,2027-07-31,2027-07-31,equity,50\n'),'NGN millions')
    with pytest.raises(DocumentError,match='Reconciliation failed'):gateway.submit_statements(a,proof,p['proposal'],NOTE)
    assert not gateway.list_assets(a)
def test_tampered_proof(gateway):
    a=gateway.login('analyst_a',PW);p,proof=gateway.preview_statements(a,[(BOOK,'.xlsx')],'NGN millions');raw=bytearray(base64.urlsafe_b64decode(proof));raw[-1]^=1
    with pytest.raises(Denied):gateway.submit_statements(a,base64.urlsafe_b64encode(raw).decode(),p['proposal'],NOTE)
def csrf(c):return re.search(r'name="csrf" value="([^"]+)"',c.get('/').text)[1]
def browser(g):
    c=TestClient(create_app(g),base_url=ORIGIN,raise_server_exceptions=False);assert c.post('/login',headers=HEAD,data={'csrf':csrf(c),'username':'analyst_a','password':PW}).status_code==200;return c
def test_http_review_submit(gateway):
    c=browser(gateway);token=csrf(c);r=c.post('/statements/preview',headers=HEAD,data={'csrf':token,'unit':'NGN millions','confirm':'yes'},files=[('file',('fixture.xlsx',BOOK)),('file',('cf.csv',CF))]);assert r.status_code==200,r.text[:500];assert 'Review comprehensive financial statements' in r.text and 'DuPont ROE' in r.text
    proof=re.search(r'name="proof" value="([^"]+)"',r.text)[1];mapping=html.unescape(re.search(r'<textarea name="mapping"[^>]*>(.*?)</textarea>',r.text,re.S)[1]);fields={'csrf':token,'proof':proof,'mapping':mapping,'note':NOTE,'confirm':'yes'}
    r=c.post('/statements/submit',headers=HEAD,files={k:(None,v) for k,v in (fields|{'intent':'review'}).items()});assert r.status_code==200 and 'Review comprehensive' in r.text
    r=c.post('/statements/submit',headers=HEAD,files={k:(None,v) for k,v in fields.items()});assert r.status_code==200,r.text[:500];assert 'PENDING' in r.text and 'Download JSON' not in r.text
def test_http_origin_denied(gateway):
    c=browser(gateway);r=c.post('/statements/preview',headers={'Origin':'https://example.invalid'},data={'csrf':csrf(c),'confirm':'yes','unit':'NGN millions'},files={'file':('fixture.xlsx',BOOK)});assert r.status_code==403

def test_hierarchy_proposal():
    p=prepared([(BOOK,'.xlsx')]);rows=[r for r in p['evidence'] if r.get('row_role')=='subtotal'];assert rows;assert any('Ordinary Income/Expense' in r.get('account_path',[]) for r in rows)

def test_known_failure_cannot_be_omitted():
    from pemzi_commercial.statements import evaluate
    p=prepared(data('SFP,2027-07-31,2027-07-31,assets,100\nSFP,2027-07-31,2027-07-31,liabilities,40\nSFP,2027-07-31,2027-07-31,equity,50\n'));r=mapped(p)
    a=evaluate(p,[x for x in r if x['metric']!='equity']);assert any(x['status']=='FAIL' and 'omitted' in x['check'] for x in a['checks']);assert len(a['initial_failed_checks'])==1
