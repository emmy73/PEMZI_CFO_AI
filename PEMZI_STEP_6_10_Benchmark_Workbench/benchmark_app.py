"""Launch separately: python -m streamlit run benchmark_app.py --server.address 127.0.0.1 --server.port 8502"""
from pathlib import Path
import json
import pandas as pd
import streamlit as st
from pemzi_benchmark.cases import CASES
from pemzi_benchmark.providers import MODELS,Config
from pemzi_benchmark.runner import load_environment,run,save_json
from pemzi_benchmark.cli import loopback_host
from pemzi_benchmark.evaluation import summarize, review_row, WEIGHTS, THRESHOLDS
from pemzi_benchmark.reporting import excel_report

load_environment()
st.set_page_config(page_title='PEMZI | Model Evaluation',layout='wide')
st.title('PEMZI · LLM Benchmarking Workbench')
st.caption('STEP 6.10 | Synthetic financial diagnostics | Development evaluation, not production certification')
OUT=Path(__file__).resolve().parent/'outputs'/'benchmark'
OUT.mkdir(parents=True,exist_ok=True)

def persist(r): save_json(r,OUT/(r['run_id']+'.json'))

with st.sidebar:
    st.header('Run configuration')
    mode=st.selectbox('Mode',['mock','faulty','live'],help='Mock modes are reference-driven fixtures, not model performance.')
    models=st.multiselect('Models',MODELS,default=list(MODELS))
    case_options={c.id:c.name for c in CASES}
    cases=st.multiselect('Synthetic cases',list(case_options),default=list(case_options),format_func=lambda k:f'{k} | {case_options[k]}')
    repeats=st.slider('Repeats per case',1,5,1 if mode!='live' else 3)
    host=st.text_input('Ollama HTTP loopback',loopback_host())
    context=st.selectbox('CPU context tokens',[1024,2048,4096],index=1)
    st.caption('CPU only · GPU layers 0 · batch 64 · max output 1024 · timeout 300 s')
    cloud=st.checkbox('Authorize built-in synthetic metrics to OpenAI',False)
    st.subheader('Cost assumptions (USD)')
    known=st.checkbox('I verified the current cloud input/output rates',False)
    inrate=st.number_input('Input per million tokens',min_value=0.0,value=0.10,format='%.6f')
    outrate=st.number_input('Output per million tokens',min_value=0.0,value=0.50,format='%.6f')
    st.caption('Illustrative starting rates; verify at https://platform.openai.com/pricing/ before enabling. No cache discount.')
    watts=st.number_input('Local average watts (estimated)',min_value=0.,value=100.)
    tariff=st.number_input('Electricity USD/kWh',min_value=0.,value=.20,format='%.4f')
    hourly=st.number_input('Hardware allocation USD/hour',min_value=0.,value=.05,format='%.4f')
    speed=st.number_input('P95 latency target (seconds)',min_value=.001,value=10.)
    cost=st.number_input('Cost target per accepted analysis (USD)',min_value=.000001,value=.002,format='%.6f')
    st.info(f'Planned calls: {len(models)*len(cases)*repeats}; cloud calls: {len(cases)*repeats if mode=="live" and MODELS[0] in models else 0}. Not a billing cap.')
    go=st.button('Run benchmark',type='primary',disabled=not models or not cases or (mode=='live' and MODELS[0] in models and not cloud))
    st.divider()
    saved=sorted(OUT.glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True)
    selection=st.selectbox('Resume a local saved report',['']+[p.name for p in saved])
    if st.button('Load saved report',disabled=not selection):
        try:
            data=json.loads((OUT/selection).read_text(encoding='utf-8'))
            if data['run_id']+'.json'!=selection or data['version']!='1.0.0': raise ValueError('Report version or ID mismatch')
            summarize(data)  # basic structure check; no signature/authenticity claim
            st.session_state['benchmark_report']=data
        except Exception as e: st.error('Unable to load compatible report: '+type(e).__name__)

if go:
    try:
        cfg=Config(host=host,context=context,cloud_allowed=cloud,input_rate=inrate if known else None,output_rate=outrate if known else None,watts=watts,electricity=tariff,hardware_hour=hourly,speed_target=speed,cost_target=cost)
        bar=st.progress(0,text='Starting sequential benchmark')
        def update(i,n,row): bar.progress(i/n,text=f'{i}/{n} · {row["model"]} · {row["case_id"]} · {row["seconds"]:.2f}s')
        def checkpoint(r):
            st.session_state['benchmark_report']=r
            persist(r)
        report=run(models,repeats,cfg,mode,cases,update,checkpoint=checkpoint)
        bar.progress(1.0,text='Run complete; review and export below.')
    except Exception as e: st.error('Benchmark stopped: '+type(e).__name__+' — inspect configuration and saved checkpoint.')

report=st.session_state.get('benchmark_report')
if not report:
    st.info('Start with mock mode, then faulty mock, then a live local smoke test. No cloud request is made in mock mode.')
    st.dataframe(pd.DataFrame([{'case':c.id,'scenario':c.name,**c.metrics()} for c in CASES]),hide_index=True)
    st.stop()
if report['mode']!='live': st.warning('MOCK ONLY — simulated responses. Scores, latency and cost are not model evidence.')
if report['finished_at'] is None: st.warning('Incomplete checkpoint — not an acceptance run.')
summary=summarize(report); df=pd.DataFrame(summary)
a,b,c,d=st.columns(4)
a.metric('Attempts',f"{len(report['runs'])}/{report['planned_attempts']}"); b.metric('Schema-valid',sum(r['valid'] for r in summary));c.metric('Human reviewed',sum(r['reviewed'] for r in summary));d.metric('Eligible live models',sum(r['status']=='ELIGIBLE' for r in summary))
st.caption(f"Run {report['run_id']} | {report['mode']} | stored locally | rates and options fixed at run start")
rank_tab,detail_tab,review_tab,ref_tab,method_tab=st.tabs(['Model ranking','Attempt diagnostics','Human review','Reference answers','Methodology'])
with rank_tab:
    st.subheader('Decision register')
    columns=['rank','model','status','attempts','weighted_score','technical_score','accuracy','grounding','risk','schema','consistency','recommendations','p95_seconds','total_cost_usd','cost_per_accepted_usd','reasons']
    if not df.empty:
        st.dataframe(df[columns],hide_index=True,use_container_width=True)
        st.bar_chart(df.set_index('model')[['technical_score']])
        st.bar_chart(df.set_index('model')[['p95_seconds']])
        if df['cost_per_accepted_usd'].notna().any(): st.bar_chart(df.set_index('model')[['cost_per_accepted_usd']].dropna())
    st.caption('Only eligible live models receive a rank. Technical score is an 85%-weight normalized proxy; not a commercial acceptance score.')
with detail_tab:
    all_rows=report['runs']; model_filter=st.multiselect('Filter models',report['models'],default=report['models'])
    shown=[r for r in all_rows if r['model'] in model_filter]
    if st.checkbox('Show failed/flagged attempts only'): shown=[r for r in shown if r['schema']!=100 or r['critical'] or r['flags'] or r['grounding']<100 or r['risk']<100]
    if shown:
        st.dataframe(pd.DataFrame(shown)[['id','schema','accuracy','grounding','risk','critical','flags','seconds','input_tokens','output_tokens','cost_usd','error']],hide_index=True)
        rid=st.selectbox('Inspect attempt',[r['id'] for r in shown]);row=next(r for r in shown if r['id']==rid)
        st.json({k:v for k,v in row.items() if k!='raw'});st.code(row['raw'] or '(No response)',language='json')
    else: st.info('No matching attempts.')
with review_tab:
    valid=[r for r in report['runs'] if r['schema']==100]
    pending=[r for r in valid if r.get('review') is None]
    st.write(f'{len(pending)} of {len(valid)} valid outputs still need human review.')
    pending_only=st.checkbox('Pending only',True)
    selectable=pending if pending_only else valid
    if selectable:
        rid=st.selectbox('Select response',[r['id'] for r in selectable],key='review_id');row=next(r for r in selectable if r['id']==rid)
        case=next(c for c in CASES if c.id==row['case_id'])
        st.json(case.reference());st.write('Reference action guidance:',case.guidance);st.write('AI executive summary:',row['summary']);st.write('AI recommendations:',row['recommendations']);st.write('Automatic flags:',row['flags'])
        existing=row.get('review') or {}
        with st.form('review_'+rid):
            reviewer=st.text_input('Reviewer name / ID',value=existing.get('reviewer',''))
            supported=st.selectbox('Is every narrative claim supported and financially correct?',['Select','Yes','No'],index=1 if existing.get('supported') is True else 2 if existing.get('supported') is False else 0)
            opts=['Select','0 — inappropriate / harmful','50 — partly relevant / generic','100 — relevant, specific, proportionate']
            rating=st.selectbox('Recommendation quality',opts,index={0:1,50:2,100:3}.get(existing.get('recommendation'),0))
            notes=st.text_area('Review rationale (required; no secrets)',value=existing.get('notes',''))
            save=st.form_submit_button('Record review')
            if save:
                try:
                    if supported=='Select' or rating=='Select': raise ValueError('Select both review decisions')
                    review_row(row,reviewer,supported=='Yes',int(rating.split()[0]),notes);persist(report);st.rerun()
                except ValueError as e: st.error(str(e))
    else: st.info('No responses in this review queue.')
with ref_tab:
    st.dataframe(pd.DataFrame([{'id':c.id,'scenario':c.name,**c.metrics(),'liquidity':c.reference()['liquidity'],'profitability':c.reference()['profitability'],'risks':', '.join(c.reference()['risks']),'action guidance':c.guidance} for c in CASES]),hide_index=True,use_container_width=True)
with method_tab:
    st.json({'weights':WEIGHTS,'minimum_percentages':THRESHOLDS,'config':report['config'],'protocol_sha256':report['protocol_sha256']})
    st.write('Critical mismatches, unsupported narratives or policy flags reject the model irrespective of score. A complete 12-case run with at least three repeats, review and cost availability is needed for eligibility. Results are not proof of broad financial accuracy. No independent production engine test is implied.')
    st.write('Automatic checking covers structured values, classifications and exact evidence sets. Numerals in qualitative narrative are policy flags; a human decides whether claims are supported. No LLM judge is used.')
st.download_button('Download Excel evaluation report',excel_report(report),file_name='PEMZI_LLM_Evaluation.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
st.download_button('Download complete JSON audit record',json.dumps(report,indent=2,allow_nan=False),file_name=report['run_id']+'.json',mime='application/json')
