import os
import streamlit as st
from pemzi_security.core import Gateway,key_file,GOALS,PERIODS,Denied,IntegrityError
st.set_page_config(page_title='PEMZI Security Workbench',layout='wide')
st.title('PEMZI | Security & Governance')
st.warning('Synthetic local laboratory only. No real client data. Legacy workbenches are not protected by this gateway.')
try:
    g=Gateway('outputs/security',key_file(os.environ['PEMZI_SECURITY_KEY_FILE']))
except Exception:
    st.error('Security store unavailable. Initialize using the operator CLI; verify key and audit integrity.'); st.stop()
if 'auth_token' not in st.session_state:
    with st.form('login',clear_on_submit=True):
        username=st.text_input('Account'); password=st.text_input('Password',type='password'); submit=st.form_submit_button('Sign in')
    if submit:
        try: st.session_state.auth_token=g.login(username,password); st.rerun()
        except Exception: st.error('Login denied or store unavailable.')
    st.stop()
token=st.session_state.auth_token
try: identity=g.whoami(token)
except Exception:
    st.session_state.pop('auth_token',None); st.rerun()
st.caption(f"Account: {identity['username']} | Tenant: {identity['tenant']} | Project: {identity['project']} | Role: {identity['role']}")
if st.button('Sign out'):
    try: g.logout(token)
    finally: st.session_state.pop('auth_token',None)
    st.rerun()
try:
    if identity['role']=='analyst':
        with st.form('submit'):
            goal=st.selectbox('Synthetic business objective',GOALS); period=st.selectbox('Reporting period',PERIODS); go=st.form_submit_button('Submit governed workflow')
        if go: g.submit(token,goal,period); st.rerun()
    jobs=g.list_jobs(token); st.subheader('Authorized workflows'); st.dataframe(jobs,width='stretch',hide_index=True)
    if jobs:
        jid=st.selectbox('Inspect request',[j['id'] for j in jobs]); job=g.get(token,jid); st.json(job)
        if identity['role']=='reviewer' and job['status']=='WAITING_APPROVAL':
            with st.form('decision_'+jid):
                confirmed=st.checkbox('I reviewed this exact objective, period, fingerprint and financial preview.'); decision=st.radio('Decision',['Reject','Approve']); decided=st.form_submit_button('Record decision')
            if decided:
                if not confirmed: st.warning('Review confirmation required.')
                else: g.decide(token,jid,job['fp'],decision=='Approve'); st.rerun()
        report=job['data'].get('approved_result',{}).get('report')
        if report:
            st.download_button('Download authorized synthetic report',report['markdown'],file_name=f'{jid}.md',mime='text/markdown')
    if identity['role'] in ('reviewer','auditor'):
        st.subheader('Scoped audit events'); st.dataframe(g.audit(token),width='stretch',hide_index=True)
except Denied:
    st.error('Operation denied. Check role, scope, state, duplicate business objective or emergency halt.')
except IntegrityError:
    st.error('Integrity check failed. Stop operations and contact the trusted operator.')
except Exception:
    st.error('Operation failed. Inspect local configuration and protected audit records.')
