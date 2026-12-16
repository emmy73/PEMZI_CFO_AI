"""Synthetic batch and workbook-link acceptance tests."""
import io,zipfile,re,html,json,os
import pytest
from openpyxl import Workbook
from openpyxl.workbook.external_link.external import ExternalLink,ExternalBook
from openpyxl.packaging.relationship import Relationship
from pemzi_commercial.documents import extract,parse_isolated,combine_documents,DocumentError,MAX_FILES,MAX_FILE
from pemzi_commercial.core import Commercial,Denied
from pemzi_commercial.finance import parse_csv
from pemzi_commercial.web import create_app
from fastapi.testclient import TestClient
HEADER='period,revenue,expense,budget_revenue,budget_expense\n'
A=(HEADER+'2027-01,100,80,90,70\n').encode();B=(HEADER+'2027-02,200,150,210,160\n').encode();NOTE='Compared all source amounts and units; same entity and scope.'
ORIGIN='http://127.0.0.1:8509';HEAD={'Origin':ORIGIN};PW='synthetic-password-2027'
def linked_book():
    w=Workbook();s=w.active;s.append(HEADER.strip().split(','));s.append(['2027-01',100,80,90,70]);s['A1'].hyperlink='https://example.invalid/source'
    link=ExternalLink(externalBook=ExternalBook(id='rId1'));link.file_link=Relationship(type='externalLinkPath',Target='file:///does-not-exist.xlsx',TargetMode='External');w._external_links.append(link)
    b=io.BytesIO();w.save(b);return b.getvalue()
def alter(raw,name,content):
    b=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as src,zipfile.ZipFile(b,'w') as dst:
        for i in src.infolist():
            if i.filename!=name:dst.writestr(i,src.read(i))
        dst.writestr(name,content)
    return b.getvalue()
def test_passive_xlsx_links():
    d=parse_isolated(linked_book(),'.xlsx');assert any('ignored' in x for x in d['warnings']);assert d['evidence'][1]['cells'][1]=='100'
@pytest.mark.parametrize('part,content',[('xl/vbaProject.bin',b'fake'),('xl/embeddings/object1.bin',b'fake'),('xl/activeX/activeX1.bin',b'fake'),('xl/externalLinks/externalLink1.xml',b'<externalLink xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><ddeLink/></externalLink>'),('xl/worksheets/_rels/sheet1.xml.rels',b'<Relationships><Relationship Type="unknown" TargetMode="External" Target="file:///private"/></Relationships>')])
def test_active_or_unknown_denied(part,content):
    with pytest.raises(DocumentError):extract(alter(linked_book(),part,content),'.xlsx')
def test_batch_nonoverlap():
    d=combine_documents([(linked_book(),'.xlsx'),(B,'.csv')],'NGN millions');assert len(parse_csv(d['batch_proposed']))==2;assert len(d['sources'])==2;assert len(set(r['id'] for r in d['evidence']))==len(d['evidence']);assert d['evidence'][-1]['source_id']=='D02'
@pytest.mark.parametrize('other,ext',[((HEADER+'2027-01,102,80,90,70\n').encode(),'.csv'),(b'2027 January budget report','.txt')])
def test_overlap_and_incomplete(other,ext):
    d=combine_documents([(A,'.csv'),(other,ext)],'NGN millions');assert not d['batch_refs'];assert d['batch_proposed']==HEADER
@pytest.mark.parametrize('case',['identical','too_many','invalid_second','empty','wrong_unit','total_size'])
def test_batch_invalid(case):
    files=[(A,'.csv'),(B,'.csv')];unit='NGN millions'
    if case=='identical':files=[(A,'.csv')]*2
    if case=='too_many':files=[(A,'.csv')]*(MAX_FILES+1)
    if case=='invalid_second':files[1]=(b'invalid','.xlsx')
    if case=='empty':files=[]
    if case=='wrong_unit':unit='USD'
    if case=='total_size':files=[(bytes([65+i])*MAX_FILE,'.txt') for i in range(5)]
    with pytest.raises(DocumentError):combine_documents(files,unit)
@pytest.fixture
def g(tmp_path):
    g=Commercial(tmp_path,os.urandom(32))
    for name,tenant,role in [('analyst_a','DEMO_A','analyst'),('reviewer_a','DEMO_A','reviewer'),('analyst_b','DEMO_B','analyst')]:g.provision(name,tenant,'CFO',role,PW)
    return g
def test_gateway_batch(g):
    a=g.login('analyst_a',PW);r=g.login('reviewer_a',PW);b=g.login('analyst_b',PW)
    p,proof=g.preview_documents(a,[(A,'.csv'),(B,'.csv')],'NGN millions');assert not g.list_assets(a)
    with pytest.raises(Denied):g.submit_document_accounts(b,proof,p['proposed'],p['references'],NOTE)
    with pytest.raises(Denied):g.preview_documents(r,[(A,'.csv')],'NGN millions')
    aid=g.submit_document_accounts(a,proof,p['proposed'],p['references'],NOTE);asset=g.get_asset(a,aid);assert asset['status']=='PENDING';assert asset['data']['analysis']['total']['operating_profit']=='70.0000'
    with pytest.raises(Denied):g.export(a,aid,'json')
    assert g.decide_asset(r,aid,asset['fp'],True)=='APPROVED'
    for fmt in ('xlsx','docx','pdf','json'):
        raw,_=g.export(a,aid,fmt);assert raw
        if fmt=='json':assert len(json.loads(raw)['data']['document_provenance']['sources'])==2
    assert g.verify_audit()['seq']>0
def csrf(c):return re.search(r'name="csrf" value="([^"]+)"',c.get('/').text)[1]
def browser(g):
    c=TestClient(create_app(g),base_url=ORIGIN,raise_server_exceptions=False);assert c.post('/login',headers=HEAD,data={'csrf':csrf(c),'username':'analyst_a','password':PW}).status_code==200;return c
def test_http_multiple(g):
    c=browser(g);token=csrf(c); fields={'csrf':token,'confirm':'yes','unit':'NGN millions'};files=[('file',('a.xlsx',linked_book())),('file',('b.csv',B))]
    r=c.post('/documents/preview',headers=HEAD,data=fields,files=files);assert r.status_code==200,r.text[:500];assert 'Source documents (upload order)' in r.text
    proof=re.search(r'name="proof" value="([^"]+)"',r.text)[1];text=html.unescape(re.search(r'<textarea name="text"[^>]*>(.*?)</textarea>',r.text,re.S)[1]);refs=html.unescape(re.search(r'<textarea name="refs"[^>]*>(.*?)</textarea>',r.text,re.S)[1]);assert len(parse_csv(text))==2
    r=c.post('/documents/submit',headers=HEAD,files={k:(None,v) for k,v in {'csrf':token,'proof':proof,'text':text,'refs':refs,'note':NOTE,'confirm':'yes'}.items()});assert r.status_code==200,r.text[:500];assert 'PENDING' in r.text
def test_http_duplicate_scalar(g):
    c=browser(g);parts=[('csrf',(None,csrf(c))),('confirm',(None,'yes')),('unit',(None,'NGN millions')),('unit',(None,'NGN')),('file',('a.csv',A)),('file',('b.csv',B))]
    assert c.post('/documents/preview',headers=HEAD,files=parts).status_code==403
