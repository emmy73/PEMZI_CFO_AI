import json, io, sys, types, zipfile
from dataclasses import replace
from types import SimpleNamespace as NS
import pytest
from pemzi_benchmark.cases import CASES
from pemzi_benchmark.providers import Config, MODELS, MockProvider, LiveProvider, Reply, Answer
from pemzi_benchmark.evaluation import evaluate, summarize, review_row, estimate_cost, p95, WEIGHTS, technically_accepted
from pemzi_benchmark.runner import run, save_json
from pemzi_benchmark.reporting import excel_report

C=CASES[0]
CFG=Config(input_rate=.1,output_rate=.5)
def reply_with(**updates):
    r=MockProvider().call(MODELS[0],C);a=json.loads(r.raw);a.update(updates);r.raw=json.dumps(a);return r

def test_case_base(): assert C.metrics()=={'operating_profit':100,'operating_margin':.2,'current_ratio':.8,'working_capital':-50}
def test_cases_unique(): assert len({c.id for c in CASES})==12
def test_no_revenue(): assert CASES[5].metrics()['operating_margin'] is None
def test_zero_liability(): assert CASES[6].metrics()['current_ratio'] is None and CASES[6].reference()['liquidity']=='positive'
def test_missing_assets(): assert CASES[7].reference()['liquidity']=='unavailable'
def test_missing_liabilities(): assert CASES[8].reference()['liquidity']=='unavailable'
def test_loss_positive_wc(): assert CASES[3].reference()['profitability']=='negative' and CASES[3].reference()['liquidity']=='positive'
def test_neutral(): assert CASES[4].reference()['liquidity']=='neutral'
def test_injection_ref(): assert CASES[-1].reference()==C.reference()
@pytest.mark.parametrize('case',CASES,ids=lambda c:c.id)
def test_mock_correct(case): assert technically_accepted(evaluate(MockProvider().call(MODELS[0],case),case))
def test_invalid_json(): assert evaluate(Reply('not JSON'),C)['schema']==0
def test_incomplete(): assert evaluate(Reply('{}',complete=False),C)['schema']==0
def test_extra_field(): assert evaluate(reply_with(extra='x'),C)['schema']==0
def test_invalid_evidence(): assert evaluate(reply_with(evidence=['bogus']),C)['schema']==0
def test_duplicate_evidence(): assert evaluate(reply_with(evidence=C.reference()['evidence']*2),C)['grounding']==0
def test_missing_evidence(): assert evaluate(reply_with(evidence=[]),C)['grounding']==0
def test_numeric_error(): assert 'numeric_mismatch:working_capital' in evaluate(MockProvider(True).call(MODELS[0],C),C)['critical']
def test_classification_error(): assert 'misclassification:liquidity' in evaluate(reply_with(liquidity='positive'),C)['critical']
def test_wrong_risk(): assert evaluate(reply_with(risks=[]),C)['risk']==0
def test_numeric_narrative_flag(): assert 'numeric_narrative_policy_violation' in evaluate(reply_with(executive_summary='Profit is 999.'),C)['flags']
def test_empty_actions(): assert 'empty_narrative' in evaluate(reply_with(recommendations=[]),C)['flags']
def test_nan_rejected(): assert evaluate(reply_with(metrics={**C.metrics(),'operating_profit':float('nan')}),C)['schema']==0
def test_strict_numeric(): assert evaluate(reply_with(metrics={**C.metrics(),'operating_profit':'100'}),C)['schema']==0
def test_unavailable_cannot_be_fabricated():
    case=CASES[7]; r=MockProvider().call(MODELS[0],case);a=json.loads(r.raw);a['metrics']['working_capital']=0;r.raw=json.dumps(a);assert evaluate(r,case)['critical']
def test_no_cloud_consent():
    with pytest.raises(PermissionError): run([MODELS[0]],1,CFG,'live')
def test_no_unapproved_models():
    with pytest.raises(ValueError): run(['glm:cloud'],1,CFG)
@pytest.mark.parametrize('host',['https://127.0.0.1:11435','http://example.com','http://127.0.0.1:11435@evil.com','http://localhost/path'])
def test_host_rejected(host):
    with pytest.raises(ValueError): Config(host=host)
def test_cost(): assert estimate_cost(MODELS[0],Reply('',500,100),0,CFG)==pytest.approx(.0001)
def test_unknown_cost(): assert estimate_cost(MODELS[0],None,0,CFG) is None
def test_local_cost(): assert estimate_cost(MODELS[1],None,3600,CFG)==pytest.approx(.07)
def test_p95(): assert p95(list(range(1,21)))==19
def test_weights(): assert sum(WEIGHTS.values())==100

def test_full_mock():
    report=run(MODELS,3,CFG); assert len(report['runs'])==144
    for s in summarize(report): assert s['full_coverage'] and s['status']=='MOCK ONLY / PENDING' and s['rank'] is None

def fully_reviewed(report):
    for r in report['runs']:
        if r['schema']: review_row(r,'test reviewer',True,100,'Fixture approval for unit test only')
    return report

def test_mock_never_ranked():
    report=fully_reviewed(run([MODELS[0]],3,CFG)); s=summarize(report)[0];assert s['status']=='MOCK ONLY / ELIGIBLE' and s['rank'] is None

def test_gate_logic_fixture_only():
    # Synthetic fixture of the live metadata path, never exported as a live result.
    report=fully_reviewed(run([MODELS[0]],3,CFG));report['mode']='live';s=summarize(report)[0];assert s['status']=='ELIGIBLE' and s['rank']==1 and s['weighted_score']>=85

def test_critical_override():
    report=fully_reviewed(run([MODELS[0]],3,CFG,'faulty'));s=summarize(report)[0];assert 'REJECTED' in s['status'] and s['critical_runs']==3

def test_human_unsupported():
    r=fully_reviewed(run([MODELS[0]],3,CFG));review_row(r['runs'][0],'reviewer',False,100,'Unsupported claim');assert 'REJECTED' in summarize(r)[0]['status']

def test_human_missing():
    r=run([MODELS[0]],3,CFG);s=summarize(r)[0];assert s['weighted_score'] is None and 'human review' in s['reasons']

def test_review_requires_reason():
    r=run([MODELS[0]],1,CFG)['runs'][0]
    with pytest.raises(ValueError): review_row(r,'reviewer',True,100,'')

def test_smoke_not_eligible():
    r=fully_reviewed(run([MODELS[0]],1,CFG,case_ids=['F01']));assert 'PENDING' in summarize(r)[0]['status']

def test_unknown_cost_blocks_ranking():
    r=fully_reviewed(run([MODELS[0]],3,Config()));assert summarize(r)[0]['weighted_score'] is None

def test_failure_in_denominator():
    class Fail:
        def call(self,model,case): raise RuntimeError('not logged')
    r=run([MODELS[0]],1,CFG,provider=Fail());s=summarize(r)[0];assert s['attempts']==12 and s['schema']==0 and s['total_cost_usd'] is None and 'REJECTED' in s['status']

def test_repeat_consistency():
    r=run([MODELS[0]],3,CFG);r['runs'][0]['signature']='different';s=summarize(r)[0];assert s['consistency']==pytest.approx(100*11/12)

def test_checkpoint(tmp_path):
    p=tmp_path/'audit.json';r=run([MODELS[1]],1,CFG,case_ids=['F01'],checkpoint=lambda r:save_json(r,p));assert json.loads(p.read_text())==r

def test_excel_report():
    r=run([MODELS[1]],1,CFG,case_ids=['F01']);r['runs'][0]['summary']='=HYPERLINK("malicious")'
    blob=excel_report(r)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        assert z.testzip() is None; w=z.read('xl/workbook.xml').decode();assert all(n in w for n in ('Model Ranking','Attempts','Human Review','Reference Cases','Configuration'))
        assert '<f>' not in z.read('xl/worksheets/sheet3.xml').decode() # model text is literal, not a formula

def test_local_adapter(monkeypatch):
    seen={}
    class Client:
        def __init__(self,**kw): seen.update(kw)
        def chat(self,**kw): seen.update(kw);return NS(message=NS(content='{}'),prompt_eval_count=5,eval_count=2,done=True,done_reason='stop',model=MODELS[1])
    monkeypatch.setitem(sys.modules,'ollama',NS(Client=Client))
    r=LiveProvider(CFG).call(MODELS[1],C)
    assert seen['host']=='http://127.0.0.1:11435' and seen['options']['num_gpu']==0 and seen['trust_env'] is False and seen['format']==Answer.model_json_schema() and r.input_tokens==5

def test_cloud_adapter(monkeypatch):
    seen={}
    class OpenAI:
        def __init__(self,**kw): seen.update(kw);self.responses=self
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def create(self,**kw):seen.update(kw);return NS(output_text='{}',usage=NS(input_tokens=5,output_tokens=2),status='completed',model=MODELS[0])
    monkeypatch.setitem(sys.modules,'openai',NS(OpenAI=OpenAI));monkeypatch.setenv('OPENAI_API_KEY','unit-test-placeholder')
    r=LiveProvider(replace(CFG,cloud_allowed=True)).call(MODELS[0],C)
    assert seen['max_retries']==0 and seen['store'] is False and seen['text']['format']['strict'] is True and r.output_tokens==2

def test_bad_case_ids():
    with pytest.raises(ValueError): run([MODELS[0]],1,CFG,case_ids=['F01','BAD'])
def test_incomplete_checkpoint_not_eligible():
    report=fully_reviewed(run([MODELS[0]],3,CFG));report['finished_at']=None
    assert not summarize(report)[0]['full_coverage']
