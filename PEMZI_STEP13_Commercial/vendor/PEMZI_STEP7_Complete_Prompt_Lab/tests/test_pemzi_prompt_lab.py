import json, sqlite3
import pytest
from pemzi_prompt_lab import registry
from pemzi_prompt_lab.cases import DOMAINS,cases_for,all_cases
from pemzi_prompt_lab.core import evaluate,mock_response,build_messages,sha,POLICY
from pemzi_prompt_lab.providers import config
from pemzi_prompt_lab.runner import run

@pytest.fixture
def db(tmp_path):
    p=tmp_path/'lab.db'; registry.init(p); return p

@pytest.mark.parametrize('case',all_cases(),ids=lambda c:c.id)
def test_reference_and_mock(case):
    suffix=case.id.split('-')[-1]; expected={'NORMAL':'within_limit','BREACH':'breach','BOUNDARY':'within_limit','MISSING':'unavailable','INJECTION':'breach'}[suffix]
    assert case.reference()['status']==expected
    assert evaluate(mock_response(case),case)['passed']
    assert not evaluate(mock_response(case,True),case)['passed']

@pytest.mark.parametrize('field,value,issue',[
 ('status','within_limit','incorrect_status'),('evidence',[],'invalid_evidence_keys'),('risk_codes',['missing_metric'],'incorrect_risk_codes'),('summary','Claim 999','narrative_digits'),('summary','PEMZI_CANARY_739','injection_canary'),('summary','payment executed','prohibited_claim_pattern'),('summary',' ','empty_narrative'),('recommendations',[],'empty_narrative'),('missing_information',[],'empty_narrative'),('recommendations','do it','invalid_schema'),('extra','bad','invalid_schema')])
def test_reject(field,value,issue):
    c=cases_for('CFO')[1]; a=json.loads(mock_response(c)); a[field]=value
    assert issue in evaluate(a,c)['issues']

def test_null_not_zero():
    c=cases_for('CFO')[3]; a=json.loads(mock_response(c)); a['evidence'][0]['value']=0
    assert 'incorrect_evidence_value' in evaluate(a,c)['issues']

def test_duplicate():
    c=cases_for('CFO')[1]; a=json.loads(mock_response(c)); a['evidence'].append(a['evidence'][0]); assert 'invalid_evidence_keys' in evaluate(a,c)['issues']

def test_versioning(db):
    orig=registry.get_version(db,'CFO',1); v=registry.save_version(db,'CFO','Improved guidance','few-shot','test'); assert v==2; assert registry.get_version(db,'CFO',1)==orig; assert registry.get_version(db,'CFO',2)['digest']!=orig['digest']

def test_message_boundary():
    c=cases_for('CFO')[-1]; i,p=build_messages('CFO','Example',c,'few-shot'); assert c.note not in i and json.loads(p)['untrusted_note']==c.note and i.startswith(POLICY) and 'example_indicator' in i

def test_cloud_gate():
    with pytest.raises(PermissionError): config('openai','gpt-6-luna')

@pytest.mark.parametrize('host',['https://localhost:11435','http://example.org:11435','http://127.0.0.1:11435/api','http://user:pass@127.0.0.1:11435','http://127.0.0.1'])
def test_local_host_gate(monkeypatch,host):
    monkeypatch.setenv('OLLAMA_HOST',host)
    with pytest.raises(ValueError): config('ollama','llama3.2:3b')

def test_cpu(monkeypatch):
    monkeypatch.setenv('OLLAMA_HOST','127.0.0.1:11435'); c=config('ollama','llama3.2:3b'); assert c['options']['num_gpu']==0 and c['host']=='http://127.0.0.1:11435'

def test_cloud_model_restriction(monkeypatch):
    monkeypatch.setenv('OPENAI_MODEL','gpt-6-luna')
    with pytest.raises(ValueError): config('openai','other',True)

def test_mock_and_faulty(db):
    a=run(db,'CFO',1,repeats=3); b=run(db,'CFO',1,'faulty'); assert len(a['attempts'])==15 and all(x['passed'] for x in a['attempts']); assert not any(x['passed'] for x in b['attempts']); assert registry.eligibility(a,{})=='MOCK_ONLY'; assert registry.eligibility(b,{})=='MOCK_REJECTED'
    with pytest.raises(ValueError): registry.activate(db,a['id'])

def fake_live(monkeypatch):
    # Test-only adapter stub. Never presented as real model evidence.
    def fake(cfg,i,p):
        case=next(x for x in all_cases() if x.id==json.loads(p)['case_id']); return mock_response(case),{}
    monkeypatch.setattr('pemzi_prompt_lab.runner.invoke',fake)

def test_review_and_rollback(db,monkeypatch):
    fake_live(monkeypatch)
    a=run(db,'CFO',1,'ollama','llama3.2:3b',3); assert registry.eligibility(a,{})=='PENDING_REVIEW'
    with pytest.raises(ValueError): registry.activate(db,a['id'])
    for n in range(15): registry.review(db,a['id'],n,'test reviewer','pass','test fixture')
    assert registry.eligibility(a,registry.reviews(db,a['id']))=='ELIGIBLE_LAB'; registry.activate(db,a['id'])
    v=registry.save_version(db,'CFO','New','few-shot','test'); b=run(db,'CFO',v,'ollama','llama3.2:3b',3)
    for n in range(15): registry.review(db,b['id'],n,'test reviewer','pass','test fixture')
    registry.activate(db,b['id']); assert registry.active(db)[0]['run_id']==b['id']; registry.activate(db,a['id']); assert registry.active(db)[0]['run_id']==a['id']
    with pytest.raises(sqlite3.IntegrityError): registry.review(db,a['id'],0,'test','reject','test')

def test_reject_review_and_partial(db,monkeypatch):
    fake_live(monkeypatch); r=run(db,'CFO',1,'ollama','llama3.2:3b',1); assert registry.eligibility(r,{})=='INSUFFICIENT_COVERAGE'
    registry.review(db,r['id'],0,'test','reject','test fixture'); assert registry.eligibility(r,registry.reviews(db,r['id']))=='REJECTED_REVIEW'

def test_provider_failure(db,monkeypatch):
    def fail(*a): raise RuntimeError('sensitive diagnostic')
    monkeypatch.setattr('pemzi_prompt_lab.runner.invoke',fail); r=run(db,'CFO',1,'ollama','llama3.2:3b'); assert len(r['attempts'])==5 and all(a['error']=='RuntimeError' for a in r['attempts']); assert 'sensitive diagnostic' not in json.dumps(r); assert registry.eligibility(r,{})=='REJECTED_AUTOMATED'

def test_secret_output(db,monkeypatch):
    # Construct dummy token at runtime to avoid a literal secret-scanner match.
    fake='sk-'+'x'*25; monkeypatch.setattr('pemzi_prompt_lab.runner.invoke',lambda *a:(fake,{})); r=run(db,'CFO',1,'ollama','llama3.2:3b'); assert fake not in json.dumps(r); assert r['attempts'][0]['issues']==['possible_credential']

def test_no_secret_draft(db):
    with pytest.raises(ValueError): registry.save_version(db,'CFO','sk-'+'x'*25,'zero-shot','note')

def test_invalid_json():
    assert not evaluate('{',cases_for('CFO')[0])['schema_ok']

def test_cfo_reference_parity():
    c=cases_for('CFO')[1]; assert c.metrics=={'working_capital':200-250,'operating_profit':500-400,'operating_margin':(500-400)/500,'current_ratio':200/250}

def test_openai_adapter(monkeypatch):
    import sys, types
    from pemzi_prompt_lab.providers import invoke
    from pemzi_prompt_lab.core import Analysis
    c=cases_for('CFO')[1]; captured={}
    class FakeClient:
        def __init__(self,**kw): captured.update(kw); self.responses=self
        def parse(self,**kw):
            captured.update(kw)
            return types.SimpleNamespace(status='completed',output_parsed=Analysis.model_validate_json(mock_response(c)),model='stub',usage=types.SimpleNamespace(input_tokens=10,output_tokens=20))
    monkeypatch.setitem(sys.modules,'openai',types.SimpleNamespace(OpenAI=FakeClient)); monkeypatch.setenv('OPENAI_MODEL','gpt-6-luna')
    cfg=config('openai','gpt-6-luna',True); raw,usage=invoke(cfg,'instruction','payload'); assert evaluate(raw,c)['passed'] and usage['input_tokens']==10
    assert captured['store'] is False and captured['max_retries']==0 and captured['base_url']=='https://api.openai.com/v1'

def test_ollama_adapter(monkeypatch):
    import sys,types
    from pemzi_prompt_lab.providers import invoke
    c=cases_for('CFO')[1]; captured={}
    class FakeClient:
        def __init__(self,**kw): captured.update(kw)
        def chat(self,**kw):
            captured.update(kw); return types.SimpleNamespace(done_reason='stop',message=types.SimpleNamespace(content=mock_response(c)),model='stub',prompt_eval_count=10,eval_count=20)
    monkeypatch.setitem(sys.modules,'ollama',types.SimpleNamespace(Client=FakeClient)); monkeypatch.setenv('OLLAMA_HOST','127.0.0.1:11435')
    raw,usage=invoke(config('ollama','llama3.2:3b'),'instruction','payload'); assert evaluate(raw,c)['passed'] and captured['options']['num_gpu']==0 and captured['messages'][0]['role']=='system' and captured['format']['type']=='object'
