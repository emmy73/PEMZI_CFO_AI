"""Streamlit lab, local-only launch. Do not deploy as a multi-user service."""
import json
import pandas as pd
import streamlit as st
from pemzi_rag.core import Store
from pemzi_rag.engine import ask, benchmark
from pemzi_rag.providers import config, LOCAL_MODELS
from pemzi_rag.demo import CASES

st.set_page_config(page_title='PEMZI Knowledge & RAG Lab',layout='wide')
st.title('PEMZI Knowledge & RAG Lab')
st.caption('STEP 8 | Source-grounded research • Development laboratory • Human review required')
s=Store('outputs/rag/knowledge.sqlite3'); s.seed(); cfg=config()
with st.sidebar:
    st.header('Retrieval settings')
    scope=st.text_input('Knowledge scope (exact name)', 'DEMO').strip() or 'DEMO'
    st.caption('DEMO is reserved for bundled fictional policies. All uploaded documents are private/local only.')
    provider=st.selectbox('Answer provider',['extractive','ollama','openai'],help='Extractive mode uses no LLM and incurs no API fees.')
    model=st.selectbox('Local model',LOCAL_MODELS,index=1) if provider=='ollama' else cfg['model'] if provider=='openai' else 'extractive'
    host=st.text_input('Local Ollama endpoint',cfg['host'])
    hybrid=st.checkbox('Hybrid retrieval (local nomic-embed-text required)')
    k=st.slider('Retrieved passages',1,5,3)
    cloud=st.checkbox('Authorize paid OpenAI calls for bundled synthetic data and synthetic questions only',disabled=provider!='openai' or scope!='DEMO')
    st.warning('Local-only laboratory. Do not expose to a network or use live client records without authorization.')
knowledge, query, evaluation, audit=st.tabs(['Knowledge register','Ask & verify','Evaluation','Audit metadata'])
with knowledge:
    st.subheader('Document register')
    docs=s.documents(scope)
    if docs: st.dataframe(pd.DataFrame(docs),hide_index=True,use_container_width=True)
    else: st.info('No documents in this scope.')
    if scope!='DEMO':
        with st.form('ingest'):
            source=st.text_input('Stable source ID (same ID for future revisions)')
            title=st.text_input('Title / effective date (reviewed by owner)')
            file=st.file_uploader('Authorized file',type=['txt','md','pdf','docx','csv'])
            permission=st.checkbox('I am authorized to store this document locally; no credentials are included')
            submitted=st.form_submit_button('Ingest as pending')
            if submitted:
                if not file or not permission: st.error('File and authorization required.')
                else:
                    try:
                        did=s.ingest(scope,source,title,file.name,file.getvalue()); st.success('Pending document '+did); st.rerun()
                    except Exception as e: st.error('Ingestion failed: '+type(e).__name__+' (check format, size, text and credential policy)')
        eligible=[d for d in docs if d['state'] in ('pending','approved')]
        if eligible:
            did=st.selectbox('Review document version',[d['id'] for d in eligible],format_func=lambda x: next(f"{d['source']} v{d['version']} ({d['state']})" for d in eligible if d['id']==x))
            with s.db() as c: chunks=[dict(r) for r in c.execute('SELECT locator,text,blocked FROM chunks WHERE doc_id=? ORDER BY id',(did,))]
            st.dataframe(pd.DataFrame(chunks),hide_index=True,use_container_width=True)
            reviewer=st.text_input('Reviewer name'); confirm=st.checkbox('I inspected extracted text, effective date and approval authority')
            a,b=st.columns(2)
            if a.button('Approve version',disabled=not confirm):
                try: s.approve(did,reviewer); st.rerun()
                except ValueError as e: st.error(str(e))
            if b.button('Retire version',disabled=not confirm):
                try: s.retire(did,reviewer); st.rerun()
                except ValueError as e: st.error(str(e))
    else: st.info('Bundled fictional policy fixtures are pre-approved for lab testing only; the adversarial passage is excluded.')
with query:
    st.subheader('Ask a question and inspect evidence')
    question=st.selectbox('Bundled synthetic question',[c[1] for c in CASES]) if provider=='openai' else st.text_area('Question', 'How often is the rolling cash flow forecast prepared?' if scope=='DEMO' else '',max_chars=1000)
    if st.button('Retrieve and answer',type='primary'):
        if provider=='openai' and (scope!='DEMO' or not cloud): st.error('Cloud authorization and DEMO scope required.')
        else:
            with st.spinner('Retrieving and evaluating...'):
                try: st.session_state.rag_answer=ask(s,scope,question,provider,model,k,hybrid,cloud,host)
                except ValueError as e: st.error(str(e))
    r=st.session_state.get('rag_answer')
    if r and r['scope']==scope:
        st.write('Question:',r['question']); st.write('Provider:',r['provider'],r['model']); st.write('Status:',r['status']); st.caption(r['reason'])
        a,b,c=st.columns(3); a.metric('Passages',len(r['hits'])); b.metric('Claims',len(r['claims'])); c.metric('Latency',f"{r['seconds']:.2f}s")
        lookup={h['id']:h for h in r['hits']}
        for claim in r['claims']:
            h=lookup[claim['chunk_id']]; st.text(claim['text']); st.caption(f"{h['title']} | v{h['version']} | {h['locator']} | {h['id']}"); st.text(claim['quote'])
        for h in r['hits']:
            with st.expander(f"{h['source']} v{h['version']} • {h['locator']} • score {h['score']:.3f}"):
                st.text(h['text']); st.caption(f"Source SHA-256: {h['sha']}")
        st.caption('Check source relevance, contradictions, effective dates and whether every claim follows from its quote. Citation matching is not independent semantic verification.')
        if r['status']=='DRAFT_FOR_REVIEW':
            with st.form('review_answer'):
                reviewer=st.text_input('Answer reviewer')
                decision=st.radio('Review decision',['accept_for_lab','reject'],horizontal=True)
                rationale=st.text_area('Rationale (check relevance, completeness, conflicts and source dates)')
                if st.form_submit_button('Record review'):
                    try:
                        s.review_answer(r,reviewer,decision,rationale); st.success('Review recorded; not production authorization.')
                    except ValueError as e: st.error(str(e))
            if r.get('review'): st.write('Recorded review:',r['review'])
        st.download_button('Export answer and evidence (sensitive local file)',json.dumps(r,indent=2,ensure_ascii=False),'rag_answer.json','application/json')
with evaluation:
    st.subheader('Synthetic benchmark and negative controls')
    st.dataframe(pd.DataFrame(CASES,columns=['Case','Question','Expected source','Expected phrase']),hide_index=True,use_container_width=True)
    ev_provider=st.selectbox('Evaluation provider',['extractive','mock','faulty','ollama','openai'])
    ev_model=st.selectbox('Evaluation local model',LOCAL_MODELS,index=1) if ev_provider=='ollama' else cfg['model'] if ev_provider=='openai' else ev_provider
    repeats=st.slider('Repeats per case',1,5,1)
    ev_cloud=st.checkbox('Authorize paid synthetic benchmark calls',disabled=ev_provider!='openai')
    if st.button('Run synthetic benchmark'):
        if ev_provider=='openai' and not ev_cloud: st.error('Explicit authorization required.')
        else:
            with st.spinner('Evaluating all synthetic questions...'):
                st.session_state.rag_benchmark=benchmark(s,ev_provider,ev_model,repeats,k,hybrid,ev_cloud,host)
    v=st.session_state.get('rag_benchmark')
    if v:
        m=v['summary']; st.write(m['screen']); st.caption(f"{m['provider']} • {m['model']} • {m['attempts']} attempts. Extractive/mock scores are software checks only.")
        cols=st.columns(4)
        for col,(label,key) in zip(cols,[('Hit@k','hit_at_k'),('MRR','mrr'),('Answer marker','answer_marker_rate'),('Abstention','abstention_rate')]): col.metric(label,f"{m[key]:.1%}")
        frame=pd.DataFrame([{k:r[k] for k in ('case','repeat','expected_source','rank','status','passed','seconds')} for r in v['records']]); st.dataframe(frame,hide_index=True,use_container_width=True); st.bar_chart(frame.groupby('case')['seconds'].mean())
        st.download_button('Export full benchmark JSON',json.dumps(v,indent=2,ensure_ascii=False),'rag_benchmark.json','application/json')
        st.download_button('Export benchmark summary CSV',frame.to_csv(index=False),'rag_benchmark.csv','text/csv')
with audit:
    st.subheader('Recent audit metadata (latest 200 events)')
    st.dataframe(pd.DataFrame(s.history()),hide_index=True,use_container_width=True)
    st.caption('Audit database is local and not tamper-proof. No raw question or answer content is stored in answer events; uploaded extracted text is stored in the database.')
