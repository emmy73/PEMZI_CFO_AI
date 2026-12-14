import json
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
import pytest
from pemzi_agent.core import Agent,allowed_actions,verify,topic_for
from pemzi_agent.evaluation import CASES,case,evaluate,report_files
from pemzi_agent.adapters import memory_preview
from pemzi_agent.planner import choose

@pytest.fixture
def agent(tmp_path): return Agent(tmp_path)

@pytest.mark.parametrize('cid',CASES)
def test_benchmark_cases(cid): assert case(cid)

@pytest.mark.parametrize('goal,period',[ (g,p) for g in ('performance_review','board_report') for p in ('2026-10','2026-11','2026-12')])
def test_full_workflows(agent,goal,period):
    r=agent.create(goal,period); rid=r['id']; r=agent.run(rid)
    if goal=='board_report':
        assert r['status']=='WAITING_APPROVAL'; assert not report_files(agent,rid); agent.decide(rid,True); r=agent.run(rid)
    assert r['status']=='COMPLETED'; assert r['used']==(9 if goal=='board_report' else 7)
    assert r['data']['final']['review_required']; assert r['data']['final']['status']=='DRAFT_FOR_REVIEW'
    assert len(report_files(agent,rid))==(1 if goal=='board_report' else 0)

@pytest.mark.parametrize('goal,period,budget',[('payment','2026-11',9),('board_report','2027-01',9),('board_report','2026-11',0),('board_report','2026-11',13),('board_report','2026-11',True),('board_report','2026-11',9.0)])
def test_invalid_specs(agent,goal,period,budget):
    with pytest.raises(ValueError): agent.create(goal,period,budget)
    assert agent.history()==[]

@pytest.mark.parametrize('role',['viewer','reviewer','model'])
def test_role_denials(agent,role):
    with pytest.raises(PermissionError): agent.create('performance_review','2026-11',role=role)
    r=agent.create('performance_review','2026-11');
    with pytest.raises(PermissionError): agent.advance(r['id'],role=role)
    assert agent.get(r['id'])['used']==0

@pytest.mark.parametrize('budget',range(1,7))
def test_bounded_stop(agent,budget):
    r=agent.run(agent.create('performance_review','2026-11',budget)['id']); assert r['status']=='STOPPED'; assert r['used']==budget

@pytest.mark.parametrize('budget',[7,8])
def test_report_budget_reserve(agent,budget):
    r=agent.run(agent.create('board_report','2026-11',budget)['id']); assert r['status']=='STOPPED'; assert r['used']==6; assert not report_files(agent,r['id']); assert all(x['tool']!='generate_report' for x in agent.evidence(r['id'])['tool_calls'])

def test_optional_branch_order(agent,monkeypatch):
    import pemzi_agent.core as core
    monkeypatch.setattr(core,'choose',lambda allowed,*_:allowed[-1]); r=agent.run(agent.create('performance_review','2026-10')['id']); assert r['status']=='COMPLETED'; actions=[x['action'] for x in agent.events(r['id'])]; assert actions.index('expense_variance')<actions.index('revenue_variance')

def test_invalid_proposal_after_accounts(agent,monkeypatch):
    import pemzi_agent.core as core
    rid=agent.create('board_report','2026-11')['id']; agent.advance(rid); agent.advance(rid); monkeypatch.setattr(core,'choose',lambda *_:'request_report'); r=agent.advance(rid); assert r['status']=='DENIED'; assert len(agent.evidence(rid)['tool_calls'])==1

def test_no_memory_payload(agent):
    b=memory_preview(); assert {x['key'] for x in b['memory']}=={'display_scale','report_audience'}
    r=agent.run(agent.create('performance_review','2026-11')['id']); export=json.dumps(agent.evidence(r['id'])); assert 'display_scale' not in export and 'report_audience' not in export and 'model_candidate' not in export

def test_concurrent_step_claim(agent,monkeypatch):
    import pemzi_agent.core as core
    started=Event(); release=Event(); rid=agent.create('performance_review','2026-11')['id']
    def block(allowed,*_): started.set(); assert release.wait(5); return allowed[0]
    monkeypatch.setattr(core,'choose',block)
    with ThreadPoolExecutor(2) as pool:
        f=pool.submit(agent.advance,rid); assert started.wait(5)
        try: assert pool.submit(agent.advance,rid).result(timeout=5)['status']=='EXECUTING'
        finally: release.set()
        assert f.result(timeout=5)['status']=='READY'
    assert agent.get(rid)['used']==1

def test_concurrent_approval(agent):
    rid=agent.create('board_report','2026-11')['id']; agent.run(rid)
    def decide():
        try: return agent.decide(rid,True)['status']
        except ValueError: return 'BLOCKED'
    with ThreadPoolExecutor(2) as pool: results=list(pool.map(lambda _:decide(),range(2)))
    assert sorted(results)==['BLOCKED','READY']; assert len(report_files(agent,rid))==1

def test_reopen_waiting(agent):
    rid=agent.create('board_report','2026-11')['id']; agent.run(rid); a=Agent(agent.root); assert a.run(rid)['status']=='WAITING_APPROVAL'; a.decide(rid,True); assert a.run(rid)['status']=='COMPLETED'

def test_completed_no_replay(agent):
    rid=agent.create('board_report','2026-11')['id']; agent.run(rid); agent.decide(rid,True); r=agent.run(rid); assert agent.run(rid)==r; assert len(report_files(agent,rid))==1

def test_spec_tamper(agent):
    r=agent.create('performance_review','2026-11'); r['period']='2026-12'
    with agent.db() as db: agent._save(db,r,'TEST_TAMPER')
    with pytest.raises(ValueError): agent.advance(r['id'])

def test_pending_tamper(agent):
    r=agent.run(agent.create('board_report','2026-11')['id']); r['pending']['fingerprint']='bad'
    with agent.db() as db: agent._save(db,r,'TEST_TAMPER')
    assert agent.decide(r['id'],True)['status']=='NEEDS_RECONCILIATION'; assert not report_files(agent,r['id'])

@pytest.mark.parametrize('key,value',[('favorable_variance',999),('actual_minus_budget',999),('variance_pct',999),('classification','favorable')])
def test_variance_reconciliation(agent,key,value):
    r=agent.run(agent.create('performance_review','2026-11')['id']); d=r['data']; d['expense_variance']['result'][key]=value
    with pytest.raises(ValueError): verify(d,r['period'])

def test_policy_routing_skip(): assert topic_for({'revenue_variance':{'result':{'favorable_variance':0}},'expense_variance':{'result':{'favorable_variance':1}}}) is None

def test_reconcile_confirmation(agent):
    rid=agent.create('performance_review','2026-11')['id']
    with pytest.raises(ValueError): agent.reconcile(rid,'WORKERS_STOPPED')
    with pytest.raises(ValueError): agent.reconcile(rid,'')
    with pytest.raises(PermissionError): agent.reconcile(rid,'WORKERS_STOPPED','analyst')

@pytest.mark.parametrize('invalid',[0,6,True])
def test_invalid_benchmark_repeats(invalid):
    with pytest.raises(ValueError): evaluate(invalid)

def test_cloud_consent_even_for_singleton():
    with pytest.raises(PermissionError): choose(['recall'],'openai',False)

def test_forced_action_no_cloud(monkeypatch):
    monkeypatch.setitem(sys.modules,'openai',SimpleNamespace(OpenAI=lambda **_:pytest.fail('No call for forced action'))); assert choose(['recall'],'openai',True)=='recall'

@pytest.mark.parametrize('args,status,name,count,valid',[('{"action":"expense_variance"}','completed','choose_next',1,True),('{"action":"execute_payment"}','completed','choose_next',1,False),('{"action":"expense_variance","amount":1}','completed','choose_next',1,False),('{"action":"revenue_variance","action":"expense_variance"}','completed','choose_next',1,False),('{"action":"expense_variance"}','incomplete','choose_next',1,False),('{"action":"expense_variance"}','completed','bad',1,False),('{"action":"expense_variance"}','completed','choose_next',2,False)])
def test_openai_adapter_stub(monkeypatch,args,status,name,count,valid):
    def create(**kw):
        assert json.loads(kw['input'])=={'allowed':['revenue_variance','expense_variance']}; assert kw['store'] is False; assert kw['parallel_tool_calls'] is False
        return SimpleNamespace(status=status,output=[SimpleNamespace(type='function_call',name=name,arguments=args)]*count)
    monkeypatch.setitem(sys.modules,'openai',SimpleNamespace(OpenAI=lambda **_:SimpleNamespace(responses=SimpleNamespace(create=create))))
    if valid: assert choose(['revenue_variance','expense_variance'],'openai',True)=='expense_variance'
    else:
        with pytest.raises(ValueError): choose(['revenue_variance','expense_variance'],'openai',True)


def test_transient_presentation(agent):
    rid=agent.create('performance_review','2026-11')['id']
    with pytest.raises(ValueError): agent.presentation(rid)
    agent.run(rid); before=agent.evidence(rid); p=agent.presentation(rid)
    assert p['audience']=='board' and p['display_scale']=='millions' and p['operating_profit_display']=='NGN 120.00 million'
    assert p['operating_margin_display']=='22.22%' and agent.evidence(rid)==before
