from pathlib import Path
import json, os, statistics
import streamlit as st
from dotenv import load_dotenv
from pemzi_prompt_lab import registry
from pemzi_prompt_lab.cases import DOMAINS,cases_for
from pemzi_prompt_lab.core import POLICY,build_messages,Analysis
from pemzi_prompt_lab.providers import LOCAL_MODELS
from pemzi_prompt_lab.runner import run

ROOT=Path(__file__).resolve().parent
load_dotenv(ROOT/'.env')
DB=ROOT/'outputs'/'prompt_lab'/'prompt_lab.sqlite3'
st.set_page_config(page_title='PEMZI Prompt Lab',layout='wide')
registry.init(DB)
st.title('PEMZI | Prompt Engineering Workbench')
st.caption('Development sandbox • synthetic data only • no production routing')
st.warning('Never enter credentials or real client information in prompts or review notes. Cloud runs require explicit consent.')
domain=st.sidebar.selectbox('Financial domain',list(DOMAINS))
vs=registry.versions(DB,domain)
version=st.sidebar.selectbox('Prompt version',[v['version'] for v in vs])
v=registry.get_version(DB,domain,version)
edit,lab,results,release=st.tabs(['Prompt library','Run evaluation','Results & review','Release register'])
with edit:
    st.subheader(DOMAINS[domain].title)
    st.caption(f'Version {version} | {v["digest"]}')
    with st.expander('Fixed behavioural policy'): st.code(POLICY,language=None)
    with st.form(f'edit-{domain}-{version}'):
        body=st.text_area('Editable developer guidance',v['body'],height=180,max_chars=3500)
        strategy=st.selectbox('Prompt strategy',['zero-shot','few-shot'],index=['zero-shot','few-shot'].index(v['strategy']))
        note=st.text_input('Change rationale',max_chars=500)
        if st.form_submit_button('Save new immutable version'):
            try:
                new=registry.save_version(DB,domain,body,strategy,note); st.success(f'Saved version {new}. Select it in the sidebar on next rerun.')
            except Exception as exc: st.error(str(exc))
    st.dataframe([{k:x[k] for k in ('version','strategy','note','digest','created')} for x in vs],use_container_width=True)
    preview=st.selectbox('Preview case',cases_for(domain),format_func=lambda c:c.id)
    instruction,payload=build_messages(domain,v['body'],preview,v['strategy'])
    with st.expander('Exact base instruction and case payload'):
        st.code(instruction,language=None); st.json(json.loads(payload)); st.json(Analysis.model_json_schema())
with lab:
    provider=st.radio('Provider',['mock','faulty','ollama','openai'],horizontal=True)
    model=st.selectbox('Local model',LOCAL_MODELS,index=1) if provider=='ollama' else os.getenv('OPENAI_MODEL','gpt-6-luna') if provider=='openai' else 'mock'
    if provider=='openai': st.caption('Configured cloud model: '+model)
    chosen=st.multiselect('Synthetic cases',[c.id for c in cases_for(domain)],default=[c.id for c in cases_for(domain)])
    repeats=st.slider('Repeats per case',1,5,3)
    consent=st.checkbox('I authorize sending only these synthetic cases and reviewed prompt text to OpenAI (paid requests).',disabled=provider!='openai')
    st.write(f'Planned attempts: {len(chosen)*repeats}')
    if st.button('Execute evaluation',disabled=not chosen or (provider=='openai' and not consent)):
        bar=st.progress(0)
        try:
            record=run(DB,domain,version,provider,model,repeats,chosen,consent,lambda i,n:bar.progress(i/n))
            st.session_state['latest_run']=record['id']; st.success('Evaluation saved. Open Results & review.')
        except Exception as exc: st.error(f'Run not completed: {type(exc).__name__}. Check configuration locally.')
with results:
    runs=registry.list_runs(DB)
    if not runs: st.info('Run a mock evaluation first.')
    else:
        byid={r['id']:r for r in runs}; ids=list(byid)
        rid=st.selectbox('Saved run',ids,index=ids.index(st.session_state['latest_run']) if st.session_state.get('latest_run') in ids else 0,format_func=lambda k:f"{byid[k]['domain']} v{byid[k]['version']} | {byid[k]['config']['provider']} / {byid[k]['config']['model']} | {k[:8]}")
        r=byid[rid]; rv=registry.reviews(DB,rid); attempts=r['attempts']; good=sum(x['passed'] for x in attempts)
        a,b,c,d=st.columns(4); a.metric('Automated pass rate',f'{good/len(attempts):.1%}'); b.metric('Attempts',len(attempts)); c.metric('Median seconds',f"{statistics.median(x['seconds'] for x in attempts):.2f}"); d.metric('Reviewed',f'{len(rv)}/{len(attempts)}')
        st.write('**Release gate:** '+registry.eligibility(r,rv))
        st.dataframe([{'case':x['case_id'],'repeat':x['repeat'],'passed':x['passed'],'issues':', '.join(x['issues']),'seconds':x['seconds'],'input_tokens':x['usage'].get('input_tokens'),'output_tokens':x['usage'].get('output_tokens')} for x in attempts],use_container_width=True)
        st.bar_chart({'passed':[good],'failed':[len(attempts)-good]})
        i=st.selectbox('Attempt to inspect/review',list(range(len(attempts))),format_func=lambda k:f"{k+1}: {attempts[k]['case_id']} / repeat {attempts[k]['repeat']}")
        st.json(attempts[i]['reference']); st.code(attempts[i]['raw'] or '(no response)',language=None); st.write(attempts[i]['issues'])
        if i in rv: st.json(rv[i])
        else:
            st.caption('Review summary accuracy, unsupported claims (including numbers written as words), proportionality, actions and missing information against the reference and domain task.')
            with st.form(f'review-{rid}-{i}'):
                who=st.text_input('Reviewer name or internal ID'); dec=st.radio('Narrative decision',['pass','reject']); why=st.text_area('Evidence-based rationale')
                if st.form_submit_button('Record review (immutable)'):
                    try: registry.review(DB,rid,i,who,dec,why); st.rerun()
                    except Exception as exc: st.error(str(exc))
        st.download_button('Export run and reviews (JSON)',json.dumps({'run':r,'reviews':rv,'eligibility':registry.eligibility(r,rv)},indent=2),file_name=f'prompt-run-{rid}.json',mime='application/json')
        comparable=[x for x in runs if x['domain']==r['domain'] and x['config']==r['config'] and x['repeats']==r['repeats'] and [(a['case_id'],a['repeat']) for a in x['attempts']]==[(a['case_id'],a['repeat']) for a in attempts] and x['policy_hash']==r['policy_hash'] and [a['input'] for a in x['attempts']]==[a['input'] for a in attempts]]
        st.subheader('Comparable version runs'); st.caption('Same provider settings, case inputs, repeats and policy; mock runs are never live evidence.')
        st.dataframe([{'version':x['version'],'strategy':x['strategy'],'run':x['id'][:8],'automated_pass_rate':sum(a['passed'] for a in x['attempts'])/len(x['attempts']),'median_seconds':statistics.median(a['seconds'] for a in x['attempts']),'gate':registry.eligibility(x,registry.reviews(DB,x['id']))} for x in comparable],use_container_width=True)
with release:
    st.subheader('Lab-only activation and rollback')
    st.caption('Select a fully evaluated and reviewed live run. Activating a prior eligible run rolls back the lab pointer. This does not modify app.py or ai_engine.py.')
    eligible=[r for r in registry.list_runs(DB) if registry.eligibility(r,registry.reviews(DB,r['id']))=='ELIGIBLE_LAB']
    if eligible:
        chosen_run=st.selectbox('Eligible run',eligible,format_func=lambda x:f"{x['domain']} v{x['version']} / {x['config']['model']} / {x['id'][:8]}")
        if st.button('Activate selected lab version'):
            try: registry.activate(DB,chosen_run['id']); st.success('Lab pointer updated')
            except Exception as exc: st.error(str(exc))
    else: st.info('No eligible live runs. Mock results cannot activate versions.')
    st.dataframe(registry.active(DB),use_container_width=True)
