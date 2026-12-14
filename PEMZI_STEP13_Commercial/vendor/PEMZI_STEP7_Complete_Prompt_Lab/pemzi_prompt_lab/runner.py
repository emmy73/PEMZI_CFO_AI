import uuid,time,re
from datetime import datetime,timezone
from . import registry
from .core import build_messages,evaluate,mock_response,sha,POLICY,POLICY_VERSION,canonical
from .cases import cases_for
from .providers import config,invoke

def run(path,domain,version,provider='mock',model='mock',repeats=1,case_ids=None,cloud_allowed=False,progress=None):
    if not 1<=repeats<=5: raise ValueError('Repeats must be 1–5')
    v=registry.get_version(path,domain,version); cfg=config(provider,model,cloud_allowed)
    cases=cases_for(domain); selected=[x for x in cases if case_ids is None or x.id in case_ids]
    if not selected or (case_ids is not None and set(case_ids)!={x.id for x in selected}): raise ValueError('Unknown case selection')
    record={'id':uuid.uuid4().hex,'domain':domain,'version':version,'prompt_digest':v['digest'],'prompt_body':v['body'],'policy_text':POLICY,'strategy':v['strategy'],'policy_version':POLICY_VERSION,'policy_hash':sha(POLICY),'config':cfg,'repeats':repeats,'attempts':[],'started':datetime.now(timezone.utc).isoformat()}
    for case in selected:
        instructions,payload=build_messages(domain,v['body'],case,v['strategy'])
        for n in range(1,repeats+1):
            start=time.perf_counter(); raw=''; usage={}; error=None
            try:
                if provider in ('mock','faulty'): raw=mock_response(case,provider=='faulty')
                else: raw,usage=invoke(cfg,instructions,payload)
                if re.search(r"\bsk-[A-Za-z0-9_-]{20,}",raw):
                    raw="[REDACTED: possible credential in model output]"
                    outcome={"passed":False,"schema_ok":False,"issues":["possible_credential"],"critical":True}
                else: outcome=evaluate(raw,case)
            except Exception as exc:
                # Do not persist provider exception text: it can contain credentials.
                error=type(exc).__name__; outcome={'passed':False,'schema_ok':False,'issues':['provider_error'],'critical':True}
            elapsed=time.perf_counter()-start
            record['attempts'].append({'case_id':case.id,'repeat':n,'seconds':round(elapsed,4),'raw':raw,'usage':usage,'error':error,'input':payload,'reference':case.reference(),'instruction_hash':sha(instructions),**outcome})
            if progress: progress(len(record['attempts']),len(selected)*repeats)
    registry.save_run(path,record)
    return record
