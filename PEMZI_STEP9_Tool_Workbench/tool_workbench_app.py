import json
from pathlib import Path
import streamlit as st
from pemzi_tools.engine import Engine,parse
from pemzi_tools.registry import REGISTRY,schemas
from pemzi_tools.cases import CASES
from pemzi_tools.evaluation import benchmark
from pemzi_tools.providers import LOCAL_MODELS,config

st.set_page_config(page_title='PEMZI | Tool Workbench',layout='wide')
st.title('PEMZI | Tool & Function Calling Workbench')
st.caption('Single-user synthetic development lab • roles are simulated • no payments, trades or live database writes')
root=Path(__file__).resolve().parent/'outputs'/'tools'; e=Engine(root)
role=st.sidebar.selectbox('Simulated role',['analyst','reviewer','viewer'])
tabs=st.tabs(['Tool registry','Execute','AI proposal & evaluation','Approval queue','Audit trail'])
with tabs[0]:
    st.dataframe([dict(tool=k,description=v.description,approval=v.approval) for k,v in REGISTRY.items()],use_container_width=True)
    with st.expander('Native function schemas'): st.json(schemas())
with tabs[1]:
    cid=st.selectbox('Synthetic example',list(CASES),format_func=lambda c:c+' — '+CASES[c][1]); q,name,args,ref=CASES[cid]
    st.write(q); st.caption('Edit arguments only with synthetic values. All money NGN million; rates decimal.')
    raw=st.text_area('JSON arguments',json.dumps(args,indent=2),key='args_'+cid)
    if st.button('Submit tool request',disabled=role!='analyst'):
        try: st.session_state['last_manual']=e.submit(name,parse(raw),actor=role)
        except Exception as ex: st.error('Invalid request: '+type(ex).__name__)
    if 'last_manual' in st.session_state: st.json(st.session_state['last_manual'])
with tabs[2]:
    provider=st.selectbox('Provider',['mock','faulty','openai','ollama']); model=None
    if provider=='ollama': model=st.selectbox('Local model',LOCAL_MODELS,index=1)
    if provider=='openai': st.caption('Configured model: '+config()['model'])
    selection=st.multiselect('Bundled test cases',list(CASES),default=['T01']); reps=st.number_input('Repeats',min_value=1,max_value=3,value=1,step=1)
    consent=st.checkbox('Authorize paid OpenAI calls for selected bundled synthetic tasks',disabled=provider!='openai')
    if st.button('Run selected cases',disabled=role!='analyst' or not selection or (provider=='openai' and not consent)):
        try:
            with st.spinner('Evaluating selected cases...'): st.session_state['last_benchmark']=benchmark(e,provider,model,int(reps),selection,consent)
        except Exception as ex: st.error('Evaluation failed: '+type(ex).__name__)
    if 'last_benchmark' in st.session_state:
        b=st.session_state['last_benchmark']; s=b['summary']; c=st.columns(3); c[0].metric('Attempts',s['attempts']); c[1].metric('Passed',s['passed']); c[2].metric('Mean seconds',round(s['mean_seconds'],3)); st.write(s['screen']); st.dataframe(b['records'],use_container_width=True); st.download_button('Export evaluation JSON',json.dumps(b,indent=2),'tool_evaluation.json','application/json')
        ids=[r['request_id'] for r in b['records'] if r['request_id']]
        if ids: st.json(e.get(st.selectbox('Inspect actual tool request',ids)))
with tabs[3]:
    pending=[r['id'] for r in e.history() if r['status']=='PENDING_APPROVAL']
    if not pending: st.info('No pending requests.')
    else:
        pid=st.selectbox('Pending request',pending); st.json(e.get(pid)); st.caption('Approval creates only a local fictional Markdown report. Review exact arguments and fingerprint.')
        confirm=st.checkbox('I reviewed this exact request',key='confirm_'+pid)
        a,b=st.columns(2)
        for button,approve in [(a,True),(b,False)]:
            if button.button('Approve' if approve else 'Reject',disabled=role!='reviewer' or not confirm):
                try: st.session_state['last_decision']=e.decide(pid,role,approve); st.rerun()
                except Exception as ex: st.error(type(ex).__name__)
    if 'last_decision' in st.session_state:
        result=st.session_state['last_decision']; st.json(result)
        if result['status']=='EXECUTED' and result['result'].get('report'):
            file=root/result['result']['report']; st.download_button('Download approved report',file.read_bytes(),file.name,'text/markdown')
with tabs[4]:
    h=e.history(); st.dataframe(h,use_container_width=True); st.dataframe(e.events(),use_container_width=True)
    st.download_button('Export audit metadata',json.dumps({'calls':h,'events':e.events()},indent=2),'tool_audit.json','application/json')
