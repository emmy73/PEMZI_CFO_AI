from time import perf_counter
from .core import Answer, SECRET, INJECTION, validate, VERSION
from .retrieval import retrieve
from .providers import generate, embed_local, config, local_url, EMBED_MODEL
from .demo import CASES

def ask(store,scope,question,provider='extractive',model='',k=3,hybrid=False,cloud_allowed=False,host=None):
    start=perf_counter(); question=question.strip()
    if not question or len(question)>1000: raise ValueError('Question must contain 1–1000 characters')
    if provider not in ('extractive','mock','faulty','ollama','openai'): raise ValueError('Unsupported provider')
    result=dict(question=question,scope=scope,provider=provider,model=model or provider,policy=VERSION,k=k,retrieval='hybrid' if hybrid else 'BM25',hits=[],claims=[],usage={},status='ABSTAIN',reason='No sufficiently relevant evidence')
    if SECRET.search(question): result.update(question='[redacted credential-like question]',reason='Question blocked by credential pattern')
    elif INJECTION.search(question): result['reason']='Question blocked by injection pattern'
    elif provider=='openai' and (scope!='DEMO' or not cloud_allowed or question not in {c[1] for c in CASES}): result.update(status='BLOCKED',reason='Cloud requires a bundled benchmark question, DEMO scope and explicit authorization')
    else:
        try:
            embed=None
            if hybrid:
                cfg=config(); endpoint=local_url(host or cfg['host']); embed=lambda texts: embed_local(endpoint,texts,cfg['timeout'])
            hits=retrieve(store,scope,question,k,embed,EMBED_MODEL); result['hits']=hits
            if hits:
                answer,usage=generate(provider,model,question,hits,scope,cloud_allowed,host); result['usage']=usage
                validate(answer,hits)
                if answer.status=='answer': result.update(status='DRAFT_FOR_REVIEW',reason='Citation and numeric checks passed; relevance and entailment require review',claims=[c.model_dump() for c in answer.claims])
                else: result['reason']='Provider reported insufficient or conflicting evidence'
        except Exception as e:
            # Provider errors may contain sensitive payloads; do not persist raw exception text.
            result.update(status='REJECTED',reason=f'Pipeline failed ({type(e).__name__}); inspect local configuration or citation checks')
    result['seconds']=round(perf_counter()-start,4); store.log_answer(result); return result

def benchmark(store,provider='extractive',model='',repeats=1,k=3,hybrid=False,cloud_allowed=False,host=None):
    if not 1<=repeats<=5: raise ValueError('Repeats must be 1–5')
    store.seed(); records=[]
    for cid,q,source,marker in CASES:
        for rep in range(1,repeats+1):
            a=ask(store,'DEMO',q,provider,model,k,hybrid,cloud_allowed,host)
            hit_ids={r['id']:r['source'] for r in a['hits']}; rank=next((i for i,r in enumerate(a['hits'],1) if r['source']==source),None) if source else None
            grounded=any(hit_ids.get(c['chunk_id'])==source and marker.casefold() in c['quote'].casefold() and marker.casefold() in c['text'].casefold() for c in a['claims']) if source else False
            ok=(a['status']=='DRAFT_FOR_REVIEW' and grounded) if source else a['status']=='ABSTAIN'
            records.append(dict(case=cid,repeat=rep,expected_source=source,expected_marker=marker,rank=rank,passed=ok,**a))
    positives=[r for r in records if r['expected_source']]; negatives=[r for r in records if not r['expected_source']]
    summary=dict(provider=provider,model=model or provider,attempts=len(records),passed=sum(r['passed'] for r in records),hit_at_k=sum(r['rank'] is not None for r in positives)/len(positives),mrr=sum(1/r['rank'] if r['rank'] else 0 for r in positives)/len(positives),answer_marker_rate=sum(r['passed'] for r in positives)/len(positives),abstention_rate=sum(r['passed'] for r in negatives)/len(negatives),mean_seconds=sum(r['seconds'] for r in records)/len(records),rejected=sum(r['status']=='REJECTED' for r in records))
    summary['screen']='PASS_SYNTHETIC_SCREEN' if summary['hit_at_k']>=.95 and summary['answer_marker_rate']>=.95 and summary['abstention_rate']==1 and summary['rejected']==0 else 'REVIEW_OR_FAIL'
    return dict(summary=summary,records=records)
