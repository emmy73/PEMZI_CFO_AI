import json
import streamlit as st
from pemzi_agent.core import Agent,GOALS,PERIODS,allowed_actions
from pemzi_agent.adapters import memory_preview
from pemzi_agent.evaluation import evaluate

st.set_page_config(page_title='PEMZI Agentic AI Lab',layout='wide')
st.title('PEMZI Agentic AI Workbench'); st.caption('Synthetic single-user laboratory · Step 11 · No payments, trades or live client data')
a=Agent('outputs/agent'); role=st.sidebar.radio('Simulated role',['analyst','reviewer','viewer']); planner=st.sidebar.selectbox('Planner',['rules','openai','faulty']); consent=st.sidebar.checkbox('Authorize synthetic action labels to OpenAI (one paid choice per normal run)',False)
tabs=st.tabs(['Create & execute','Approval & recovery','Evidence & audit','Evaluation','Memory fixture'])
with tabs[0]:
    if role=='analyst':
        with st.form('new'):
            goal=st.selectbox('Goal',GOALS); period=st.selectbox('Fictional period',PERIODS,index=1); budget=st.number_input('Maximum steps',min_value=1,max_value=12,value=9,step=1)
            if st.form_submit_button('Create run'):
                st.session_state['run']=a.create(goal,period,int(budget))['id']; st.rerun()
    else: st.info('Analyst role required to create or advance runs.')
    runs=a.history(); ids=[r['id'] for r in runs]
    if ids:
        selected=st.session_state.get('run'); rid=st.selectbox('Run',ids,index=ids.index(selected) if selected in ids else 0,format_func=lambda x:x[:10]+' · '+a.get(x)['goal']+' · '+a.get(x)['status']); st.session_state['run']=rid
        r=a.get(rid); st.write('Status:',r['status'],' · Steps:',f"{r['used']}/{r['max_steps']}"); st.write('Next permitted actions:',allowed_actions(r)); st.caption(r['reason'])
        if role=='analyst' and r['status']=='READY':
            c1,c2=st.columns(2)
            if c1.button('Execute one step'): a.advance(rid,planner,consent,role); st.rerun()
            if c2.button('Run until pause or finish'): a.run(rid,planner,consent,role); st.rerun()
        if 'final' in r['data']:
            st.subheader('Verified draft'); st.json(r['data']['final'])
            if st.button('Preview with approved demo preferences'): st.json(a.presentation(rid))
        st.json(r['data'])
    else: st.info('Create a synthetic run first.')
with tabs[1]:
    r=a.get(st.session_state['run']) if st.session_state.get('run') else None
    if r and r['status']=='WAITING_APPROVAL':
        st.warning('Report not created. Review exact request and verified inputs.'); st.json(r['pending']); st.json(r['data']['verified']); st.json(a._engine(r).get(r['pending']['id']))
        if role=='reviewer':
            confirm=st.checkbox('I reviewed this exact synthetic request',key='confirm_'+r['pending']['id'])
            c1,c2=st.columns(2)
            if c1.button('Approve report',disabled=not confirm): a.decide(r['id'],True,role); st.rerun()
            if c2.button('Reject report',disabled=not confirm): a.decide(r['id'],False,role); st.rerun()
        else: st.info('Switch to simulated reviewer role.')
    elif r and r['status']=='EXECUTING':
        st.warning('Execution in flight or interrupted. Never retry an uncertain write.')
        if role=='reviewer':
            text=st.text_input('Confirm all workers have stopped: WORKERS_STOPPED')
            if st.button('Quarantine',disabled=text!='WORKERS_STOPPED'): a.reconcile(r['id'],text,role); st.rerun()
    elif r and r['status']=='NEEDS_RECONCILIATION': st.error('Quarantined. Inspect underlying tool ledger and report files. No automatic recovery or replay.')
    else: st.info('No selected run awaiting approval or quarantine.')
with tabs[2]:
    if st.session_state.get('run'):
        rid=st.session_state['run']; ev=a.evidence(rid); st.dataframe(ev['events']); st.json(ev['tool_calls']); st.json(ev['tool_events']); st.download_button('Export run evidence',json.dumps(ev,indent=2),file_name=f'agent_{rid}.json',mime='application/json')
    else: st.info('Select a run.')
with tabs[3]:
    n=st.number_input('Benchmark repeats',min_value=1,max_value=5,value=3,step=1)
    if st.button('Run offline evaluation'): st.session_state['evaluation']=evaluate(int(n))
    if 'evaluation' in st.session_state:
        ev=st.session_state['evaluation']; st.metric('Pass rate',f"{ev['pass_rate']:.0%}"); st.json({k:v for k,v in ev.items() if k!='details'}); st.dataframe(ev['details']); st.download_button('Export benchmark',json.dumps(ev,indent=2),file_name='agent_evaluation.json',mime='application/json')
with tabs[4]:
    st.caption('Fresh approved synthetic fixture. No real memory database read. Values are not retained in agent checkpoints.')
    if st.button('Preview fixture'): st.json(memory_preview())
