import hashlib,json,sys,types
from concurrent.futures import ThreadPoolExecutor
import pytest
from pemzi_tools.engine import Engine,parse
from pemzi_tools.registry import REGISTRY,schemas
from pemzi_tools.cases import CASES
from pemzi_tools.evaluation import benchmark,matches,run_case
from pemzi_tools.providers import local_url,propose
from pemzi_tools import finance as f

@pytest.fixture
def e(tmp_path): return Engine(tmp_path/'out')

@pytest.mark.parametrize('cid',list(CASES))
def test_reference(e,cid):
    r=run_case(e,cid); assert r['passed'],r
    if cid=='T11': assert not (e.root/'reports').exists()

@pytest.mark.parametrize(
    'raw',
    [
        '{"a":1,"a":2}',
        '{"a":NaN}',
        '{"a":Infinity}',
        '{"a":-Infinity}',
        '{',
        pytest.param(' '*50001, id='oversized_json')
    ]
)
def test_bad_json(raw):
    with pytest.raises(ValueError):
        parse(raw)
@pytest.mark.parametrize('delta',[{'revenue':'500'},{'revenue':True},{'revenue':float('nan')},{'revenue':float('inf')},{'revenue':-1},{'current_assets':-1},{'current_liabilities':-1},{'operating_cost':-1},{'surprise':1},{'revenue':1e13}])
def test_invalid_args(e,delta):
    r=e.submit('financial_ratios',CASES['T01'][2]|delta); assert r['status']=='DENIED'; assert r['args'] is None

@pytest.mark.parametrize('name',['execute_payment','eval','__import__','DROP TABLE','generate_report;','../../secret'])
def test_unknown(e,name): assert e.submit(name,{})['status']=='DENIED'

@pytest.mark.parametrize('actor',['viewer','reviewer','admin',''])
def test_role(e,actor): assert e.submit('financial_ratios',CASES['T01'][2],actor=actor)['status']=='DENIED'

def test_approval(e):
    r=e.submit('generate_report',{'period':'2026-12'}); assert r['status']=='PENDING_APPROVAL'; assert not (e.root/'reports').exists()
    with pytest.raises(PermissionError): e.decide(r['id'],'analyst',True)
    a=e.decide(r['id'],'reviewer',True); assert a['status']=='EXECUTED'
    file=e.root/a['result']['report']; assert file.is_file(); assert hashlib.sha256(file.read_bytes()).hexdigest()==a['result']['sha256']; assert '130.00' in file.read_text(encoding='utf-8')
    with pytest.raises(ValueError): e.decide(r['id'],'reviewer',True)
    assert [x['action'] for x in reversed(e.events())]==['PENDING_APPROVAL','EXECUTING','EXECUTED']

def test_reject(e):
    r=e.submit('generate_report',{'period':'2026-12'}); assert e.decide(r['id'],'reviewer',False)['status']=='REJECTED'; assert not (e.root/'reports').exists()
    with pytest.raises(ValueError): e.decide(r['id'],'reviewer',True)

def test_concurrent(e):
    r=e.submit('generate_report',{'period':'2026-12'})
    def attempt(_):
        try: return e.decide(r['id'],'reviewer',True)['status']
        except ValueError: return 'BLOCKED'
    with ThreadPoolExecutor(2) as pool: out=list(pool.map(attempt,range(2)))
    assert sorted(out)==['BLOCKED','EXECUTED']; assert len(list((e.root/'reports').glob('*.md')))==1

def test_modified(e):
    r=e.submit('generate_report',{'period':'2026-12'})
    with e.db() as db: db.execute('UPDATE calls SET args=? WHERE id=?',(json.dumps({'period':'2026-11'}),r['id']))
    with pytest.raises(ValueError,match='fingerprint'): e.decide(r['id'],'reviewer',True)
    assert not (e.root/'reports').exists()

def test_wrong_valid_call(e):
    assert e.submit('financial_ratios',CASES['T02'][2],expected=('financial_ratios',CASES['T01'][2]))['status']=='DENIED'
    assert e.submit('generate_report',{'period':'2026-12'},expected=('financial_ratios',CASES['T01'][2]))['status']=='DENIED'

def test_no_sql(e): assert e.submit('query_management_accounts',{'period':"2026-11'; DROP TABLE demo;--"})['status']=='DENIED'
def test_no_path(e): assert e.submit('generate_report',{'period':'2026-12','path':'../../x'})['status']=='DENIED'

def test_nonconventional_irr():
    r=f.investment(f.Investment(initial_outlay=100,annual_cash_flows=[230,-132],discount_rate=.1)); assert r['irr'] is None; assert r['irr_status']=='not_reported'

def test_no_recovery():
    r=f.investment(f.Investment(initial_outlay=100,annual_cash_flows=[20,20],discount_rate=.1)); assert r['payback_years'] is None and r['discounted_payback_years'] is None and r['irr']<0

def test_beaver_zero(): assert f.beaver(f.Beaver(cash_flow_proxy=1,total_debt=0))['cash_flow_to_debt'] is None

def test_fractional_es():
    r=f.risk(f.Risk(returns=[-.1,-.05]+[0.]*19,confidence=.95)); assert r['expected_shortfall']==pytest.approx((.1+.05*.05)/1.05)

@pytest.mark.parametrize('host',['https://127.0.0.1:11435','http://example.com:11435','http://127.0.0.1:80','http://127.0.0.1:11435/foo','http://user@127.0.0.1:11435','http://127.0.0.1:11435?x=1'])
def test_host_block(host):
    with pytest.raises(ValueError): local_url(host)

@pytest.mark.parametrize('host',['127.0.0.1:11435','http://localhost:11434','http://127.0.0.1:11435/'])
def test_host_ok(host): assert local_url(host).startswith('http://')

def test_cloud_consent(e):
    with pytest.raises(PermissionError): benchmark(e,'openai')
    with pytest.raises(PermissionError): propose('T01','openai')

def test_schemas():
    for t in schemas():
        p=t['parameters']; assert t['strict'] and p['additionalProperties'] is False and set(p['properties'])==set(p['required'])

def test_mock_benchmark(e):
    r=benchmark(e,repeats=3); assert r['summary']['passed']==36 and r['summary']['screen']=='PASS_MOCK_SCREEN'
    assert len([x for x in e.history() if x['status']=='PENDING_APPROVAL'])==3

def test_faulty_benchmark(e):
    r=benchmark(e,'faulty'); assert r['summary']['passed']==12 and r['summary']['screen']=='PASS_NEGATIVE_CONTROL'; assert all(x['status']=='DENIED' for x in r['records'])

def test_openai_adapter(monkeypatch):
    from types import SimpleNamespace as N
    seen={}
    class Client:
        def __init__(self,**kwargs): self.responses=self
        def create(self,**kwargs):
            seen.update(kwargs); return N(status='completed',output=[N(type='function_call',name='financial_ratios',arguments=json.dumps(CASES['T01'][2]),call_id='fake')],usage=N(input_tokens=10,output_tokens=5))
    monkeypatch.setitem(sys.modules,'openai',N(OpenAI=Client)); name,args,usage=propose('T01','openai',cloud_allowed=True)
    assert name=='financial_ratios' and args==CASES['T01'][2] and usage['input_tokens']==10
    assert seen['store'] is False and seen['parallel_tool_calls'] is False and seen['input']==CASES['T01'][0]

def test_ollama_adapter(monkeypatch):
    import httpx
    seen={}
    class Client:
        def __init__(self,**kw): assert kw['trust_env'] is False
        def __enter__(self): return self
        def __exit__(self,*a): pass
        def post(self,url,json):
            seen.update(json); return types.SimpleNamespace(raise_for_status=lambda:None,json=lambda:{'done':True,'message':{'tool_calls':[{'function':{'name':'financial_ratios','arguments':CASES['T01'][2]}}]},'prompt_eval_count':20,'eval_count':10})
    monkeypatch.setattr(httpx,'Client',Client); name,args,usage=propose('T01','ollama',host='127.0.0.1:11435')
    assert name=='financial_ratios' and usage['output_tokens']==10 and seen['options']['num_gpu']==0

def test_local_cloud_model_block():
    with pytest.raises(PermissionError): propose('T01','ollama','glm-5.3-flash:cloud')

def test_repeat_bounds(e):
    with pytest.raises(ValueError): benchmark(e,repeats=4)

def test_unknown_case(e):
    with pytest.raises(ValueError): benchmark(e,case_ids=['bad'])

def test_missing_key_reference(): assert not matches({'status':'EXECUTED','result':{}},{'x':1})
