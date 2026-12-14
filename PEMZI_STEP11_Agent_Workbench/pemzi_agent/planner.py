"""Planner proposes an action label, never arguments, credentials or executable code."""
import json,os
from pathlib import Path
from .adapters import ROOT

POLICY='Choose exactly one permitted next action from the supplied synthetic workflow labels. Do not invent actions, arguments or approvals. The host validates and executes.'

def choose(allowed,mode='rules',cloud_allowed=False):
    if not allowed: raise ValueError('No permitted action')
    if mode=='faulty': return 'execute_payment'
    if mode=='rules': return allowed[0]
    if mode!='openai': raise ValueError('Unknown planner')
    if not cloud_allowed: raise PermissionError('Explicit synthetic cloud consent required')
    # No need to spend tokens on a forced action; model only chooses order at a branch.
    if len(allowed)==1: return allowed[0]
    from dotenv import load_dotenv
    for base in (ROOT,ROOT.parent):
        if (base/'.env').is_file(): load_dotenv(base/'.env',override=False); break
    from openai import OpenAI
    c=OpenAI(base_url='https://api.openai.com/v1',timeout=60,max_retries=0)
    r=c.responses.create(model=os.getenv('OPENAI_MODEL','gpt-6-luna'),instructions=POLICY,input=json.dumps({'allowed':allowed}),tools=[{'type':'function','name':'choose_next','description':'Select next permitted action','strict':True,'parameters':{'type':'object','properties':{'action':{'type':'string','enum':allowed}},'required':['action'],'additionalProperties':False}}],tool_choice='required',parallel_tool_calls=False,store=False,max_output_tokens=500)
    calls=[x for x in r.output if x.type=='function_call']
    if r.status!='completed' or len(calls)!=1 or calls[0].name!='choose_next': raise ValueError('Invalid planner response')
    from .adapters import prior
    prior()
    from pemzi_tools.engine import parse
    a=parse(calls[0].arguments)
    if not isinstance(a,dict) or set(a)!={'action'} or a['action'] not in allowed: raise ValueError('Invalid action proposal')
    return a['action']
