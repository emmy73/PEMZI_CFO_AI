import streamlit as st
from pathlib import Path
from datetime import datetime,timezone
from pemzi_memory.core import MemoryStore,Scope,CATALOG,SOURCES
from pemzi_memory.evaluation import benchmark
from pemzi_memory.integration import demo_context,PERIODS,TOPICS

st.set_page_config(page_title='PEMZI Memory Lab',layout='wide')
st.title('PEMZI | AI Memory Management')
st.caption('STEP 10 · Local synthetic laboratory · No external model calls')
st.warning('Scope and role selectors are simulations, not authenticated access controls. Use fictional data only. Do not enter personal information, secrets or client data.')
store=MemoryStore(Path(__file__).resolve().parent/'outputs/memory/memory.sqlite3')
with st.sidebar:
    tenant=st.selectbox('Tenant',['DEMO_A','DEMO_B'])
    project=st.selectbox('Project',['CFO','RISK'])
    owner=st.selectbox('Memory owner',['ANALYST_A','ANALYST_B'])
    role=st.selectbox('Simulated role',['owner','reviewer'])
scope=Scope(tenant,project,owner)
prefix='|'.join(scope.args)
def ts(x): return datetime.fromtimestamp(x,timezone.utc).strftime('%Y-%m-%d %H:%M UTC') if x is not None else None
def view(rows):
    return [{k:ts(v) if k in ('created','expires','approved','ts') else v for k,v in r.items()} for r in rows]
def action(fn):
    try:
        result=fn(); st.success(str(result) if result is not None else 'Completed')
        return True
    except (ValueError,PermissionError,KeyError,RuntimeError,ImportError) as e:
        st.error(f'Operation blocked: {type(e).__name__}. Check selected scope, role, inputs or prior modules.')
        return False

active=store.items(scope); all_items=store.items(scope,True); sessions=store.sessions(scope)
a,b,c=st.columns(3)
a.metric('Approved memories',len(active)); b.metric('Pending proposals',sum(r['status']=='PENDING' for r in all_items)); c.metric('Open sessions',len(sessions))
tabs=st.tabs(['Session memory','Persistent memory','Recall preview','RAG + tools','Retention & audit','Evaluation'])
with tabs[0]:
    st.subheader('Temporary working context')
    hours=st.number_input('Session lifetime (hours)',1,24,4)
    if st.button('Create session',disabled=role!='owner'):
        if action(lambda:store.start_session(scope,int(hours),role)): st.rerun()
    if sessions:
        sid=st.selectbox('Session',[r['id'] for r in sessions],key=prefix+'session',format_func=lambda x:x[:12])
        st.dataframe(view(store.notes(scope,sid)))
        with st.form(prefix+'note',clear_on_submit=True):
            note=st.text_area('Fictional note',max_chars=400)
            if st.form_submit_button('Add note',disabled=role!='owner'):
                if action(lambda:store.add_note(scope,sid,note,role)): st.rerun()
        if st.button('Close session and delete its notes',disabled=role!='owner'):
            if action(lambda:store.close_session(scope,sid,role)): st.rerun()
    else: st.info('Create a session first.')
with tabs[1]:
    st.subheader('Propose and review persistent memory')
    key=st.selectbox('Memory field',list(CATALOG))
    value=st.selectbox('Allowed value',CATALOG[key][1],key='value_'+key)
    ttl=st.number_input('Retention from proposal (days)',1,365,30)
    source=st.selectbox('Provenance (asserted label, not independent proof)',SOURCES)
    if st.button('Propose memory',disabled=role!='owner'):
        if action(lambda:store.propose(scope,key,value,int(ttl),source,role)): st.rerun()
    st.dataframe(view(all_items))
    pending=[r for r in all_items if r['status']=='PENDING']
    if pending:
        mid=st.selectbox('Pending request',[r['id'] for r in pending],key=prefix+'pending',format_func=lambda x:x[:12])
        st.json(next(r for r in pending if r['id']==mid))
        x,y=st.columns(2)
        if x.button('Approve exact proposal',disabled=role!='reviewer'):
            if action(lambda:store.decide(scope,mid,True,role)): st.rerun()
        if y.button('Reject and remove proposal',disabled=role!='reviewer'):
            if action(lambda:store.decide(scope,mid,False,role)): st.rerun()
with tabs[2]:
    st.subheader('Bounded, scoped memory recall')
    st.caption('Preview only. Memory is untrusted contextual data, never system instructions. No provider receives this bundle.')
    q=st.text_input('Recall query','Prepare a board report in the preferred currency and scale',max_chars=500)
    sid=st.selectbox('Optional session',[None]+[r['id'] for r in sessions],key=prefix+'recall_session',format_func=lambda x:'None' if x is None else x[:12])
    include=st.checkbox('Explicitly include up to three recent session notes',disabled=sid is None)
    if st.button('Preview context',disabled=role!='owner'):
        try: st.json(store.recall(scope,q,sid,include and sid is not None))
        except (ValueError,KeyError) as e: st.error(type(e).__name__)
with tabs[3]:
    st.subheader('Memory + approved knowledge + deterministic data')
    st.caption('Runs actual Step 8 and Step 9 modules on isolated fictional databases. No private source databases, external model calls or write tools.')
    period=st.selectbox('Explicit reporting period',PERIODS)
    topic=st.selectbox('Explicit policy topic',list(TOPICS))
    if st.button('Run integrated example',disabled=role!='owner'):
        try: st.json(demo_context(store,scope,period,topic,role))
        except (ValueError,PermissionError,ImportError,RuntimeError) as e: st.error(f'Integration unavailable: {type(e).__name__}. Verify Step 8 and 9 installations.')
with tabs[4]:
    st.subheader('Retention, forgetting and metadata audit')
    st.caption('Expiry is enforced on scoped access or explicit sweep, not by a background scheduler. Forgetting deletes live records but not existing backups, exports, screenshots or external caches.')
    k=st.selectbox('Forget field (active and pending)',list(CATALOG),key='forget_field')
    if st.button('Forget selected field',disabled=role!='owner'):
        if action(lambda:store.forget_key(scope,k,role)): st.rerun()
    confirm=st.text_input('Type FORGET to remove all memory and sessions in the selected scope',key=prefix+'forget_confirmation')
    if st.button('Forget entire selected scope',disabled=role!='owner' or confirm!='FORGET'):
        if action(lambda:store.forget_scope(scope,confirm,role)): st.rerun()
    if st.button('Sweep expired records'):
        if action(lambda:store.sweep(scope)): st.rerun()
    st.dataframe(view(store.audit(scope)))
with tabs[5]:
    st.subheader('Synthetic control benchmark')
    repeats=st.slider('Repeats per case',1,5,3)
    if st.button('Run deterministic evaluation'):
        r=benchmark(repeats); st.json(r['summary']); st.dataframe(r['records'])
        import json
        st.download_button('Download benchmark JSON',json.dumps(r,indent=2),'memory_benchmark.json','application/json')
