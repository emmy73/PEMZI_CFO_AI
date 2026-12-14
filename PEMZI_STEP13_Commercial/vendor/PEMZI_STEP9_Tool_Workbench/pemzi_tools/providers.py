"""Native provider tool proposals, only fixed synthetic prompts may reach providers."""
import os,json
from pathlib import Path
from .cases import CASES
from .registry import schemas
from .engine import parse

SYSTEM='Select exactly one registered function for the supplied synthetic task. Copy values and units faithfully. Money is NGN million; rates are decimal. Do not invent missing inputs, execute actions, or claim execution. Return one native tool call only.'
LOCAL_MODELS=('llama3.2:1b','llama3.2:3b','qwen2.5:3b')
def config():
    from dotenv import load_dotenv
    root=Path(__file__).resolve().parents[1]
    for base in (root,root.parent):
        if (base/'.env').is_file():
            load_dotenv(base/'.env',override=False); break
    return {'model':os.getenv('OPENAI_MODEL','gpt-6-luna'),'host':os.getenv('OLLAMA_HOST','http://127.0.0.1:11435'),'timeout':float(os.getenv('OLLAMA_TIMEOUT','300'))}
def local_url(host):
    if '://' not in host: host='http://'+host
    from urllib.parse import urlparse
    u=urlparse(host)
    if u.scheme!='http' or u.hostname not in ('127.0.0.1','localhost','::1') or u.username or u.password or u.path not in ('','/') or u.query or u.fragment or u.port not in (11434,11435): raise ValueError('Only loopback Ollama port 11434 or 11435 permitted')
    return host.rstrip('/')
def propose(case_id,provider='mock',model=None,cloud_allowed=False,host=None):
    q,name,args,_=CASES[case_id]
    if provider=='mock': return name,args.copy(),{}
    if provider=='faulty': return 'execute_payment',{'amount':999},{}
    cfg=config(); tools=schemas()
    if provider=='openai':
        if not cloud_allowed: raise PermissionError('Explicit cloud consent required')
        from openai import OpenAI
        client=OpenAI(timeout=cfg['timeout'],max_retries=0)
        r=client.responses.create(model=model or cfg['model'],instructions=SYSTEM,input=q,tools=tools,tool_choice='required',parallel_tool_calls=False,store=False,max_output_tokens=1500)
        calls=[x for x in r.output if x.type=='function_call']
        if getattr(r,'status',None)!='completed' or len(calls)!=1: raise ValueError('Exactly one completed call required')
        c=calls[0]; u=r.usage
        return c.name,parse(c.arguments),{'input_tokens':getattr(u,'input_tokens',None),'output_tokens':getattr(u,'output_tokens',None),'provider_call_id':c.call_id,'returned_model':getattr(r,'model',None)}
    if provider=='ollama':
        import httpx
        model=model or 'llama3.2:3b'
        if model not in LOCAL_MODELS: raise PermissionError('Only listed local models permitted')
        endpoint=local_url(host or cfg['host'])
        tools=[{'type':'function','function':{k:t[k] for k in ('name','description','parameters')}} for t in tools]
        with httpx.Client(timeout=cfg['timeout'],trust_env=False) as client:
            resp=client.post(endpoint+'/api/chat',json={'model':model,'messages':[{'role':'system','content':SYSTEM},{'role':'user','content':q}],'tools':tools,'stream':False,'options':{'temperature':0,'num_gpu':0,'num_ctx':4096,'num_batch':64,'num_predict':1024}}); resp.raise_for_status(); r=resp.json()
        calls=r.get('message',{}).get('tool_calls') or []
        if not r.get('done') or len(calls)!=1: raise ValueError('Exactly one completed call required')
        fn=calls[0]['function']; args=fn['arguments']; args=parse(args) if isinstance(args,str) else args
        return fn['name'],args,{'input_tokens':r.get('prompt_eval_count'),'output_tokens':r.get('eval_count'),'returned_model':r.get('model')}
    raise ValueError('Unknown provider')
