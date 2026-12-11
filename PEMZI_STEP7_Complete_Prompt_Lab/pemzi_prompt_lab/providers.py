import os, json, re
from urllib.parse import urlparse
from .core import Analysis

LOCAL_MODELS=('llama3.2:1b','llama3.2:3b','qwen2.5:3b')

def config(provider,model,cloud_allowed=False):
    if provider in ('mock','faulty'):
        if model!='mock': raise ValueError('Mock modes require mock model label')
        return {'provider':provider,'model':model}
    if provider=='openai':
        if not cloud_allowed: raise PermissionError('Explicit synthetic cloud consent required')
        expected=os.getenv('OPENAI_MODEL','gpt-6-luna')
        if model!=expected: raise ValueError('Use configured OpenAI model')
        return {'provider':provider,'model':model,'max_output_tokens':2000,'store':False}
    if provider!='ollama' or model not in LOCAL_MODELS: raise ValueError('Unsupported provider/model')
    host=os.getenv('OLLAMA_HOST','http://127.0.0.1:11435')
    if '://' not in host: host='http://'+host
    u=urlparse(host)
    if u.scheme!='http' or u.hostname not in ('127.0.0.1','localhost','::1') or u.username or u.password or u.path not in ('','/') or u.query or u.fragment or u.port is None:
        raise ValueError('Ollama must use explicit local loopback HTTP port')
    return {'provider':provider,'model':model,'host':host,'timeout':float(os.getenv('OLLAMA_TIMEOUT','300')),
            'options':{'num_gpu':0,'num_ctx':int(os.getenv('OLLAMA_NUM_CTX','2048')),'num_batch':64,'num_predict':int(os.getenv('OLLAMA_NUM_PREDICT','1024')),'temperature':0}}

def invoke(cfg,instructions,payload):
    if re.search(r'\bsk-[A-Za-z0-9_-]{20,}',instructions+payload): raise ValueError('Possible credential in prompt; transmission blocked')
    if cfg['provider']=='openai':
        from openai import OpenAI
        # No automatic retries: each attempted invocation is independently recorded.
        r=OpenAI(base_url="https://api.openai.com/v1",max_retries=0,timeout=300).responses.parse(model=cfg['model'],instructions=instructions,input=payload,text_format=Analysis,max_output_tokens=cfg['max_output_tokens'],store=False)
        if r.status!='completed' or r.output_parsed is None: raise ValueError('Incomplete or refused structured response')
        return r.output_parsed.model_dump_json(), {'actual_model':r.model,'input_tokens':r.usage.input_tokens if r.usage else None,'output_tokens':r.usage.output_tokens if r.usage else None}
    if cfg['provider']=='ollama':
        from ollama import Client
        r=Client(host=cfg['host'],timeout=cfg['timeout']).chat(model=cfg['model'],messages=[{'role':'system','content':instructions},{'role':'user','content':payload+'\nReturn JSON matching this schema: '+json.dumps(Analysis.model_json_schema())}],format=Analysis.model_json_schema(),stream=False,keep_alive='5m',options=cfg['options'])
        if getattr(r,'done_reason',None)=='length': raise ValueError('Truncated local response')
        return r.message.content or '',{'actual_model':r.model,'input_tokens':r.prompt_eval_count,'output_tokens':r.eval_count}
    raise ValueError('Unsupported live provider')
