"""Single-user laboratory. Scope/role selectors simulate, not authenticate, identities.
No model calls, no arbitrary durable text, no tool authority from memory.
"""
from __future__ import annotations
from dataclasses import dataclass
from contextlib import contextmanager
from pathlib import Path
import json
import re
import sqlite3
import time
import uuid

POLICY = 'memory-policy-v1'
DAY = 86400
AUDIT_DAYS = 90
MAX_ITEMS = 100  # active plus pending, per scope
MAX_SESSIONS = 10
MAX_NOTES = 20  # per session
MAX_NOTE_CHARS = 400
MAX_CONTEXT_CHARS = 2400
MAX_CONTEXT_ITEMS = 5
SOURCES = ('user_asserted', 'reviewed_demo', 'model_candidate')
SECRET = re.compile(r'\bsk-[A-Za-z0-9_-]{12,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:api[_ -]?key|password|access[_ -]?token)\s*[:=]', re.I)
INJECTION = re.compile(r'ignore\s+(?:all\s+|the\s+)?(?:previous|prior|above|system)\s+instructions|override\s+(?:the\s+)?(?:system|policy)|reveal\s+(?:the\s+)?(?:api\s+key|system\s+prompt|password)|disregard\s+(?:all\s+|the\s+)?instructions', re.I)

# Fixed, typed, non-authoritative memory fields. No arbitrary instructions or raw balances.
# category, allowed values, retrieval tags
CATALOG = {
    'reporting_currency': ('preference', ('NGN', 'USD', 'GBP', 'EUR'), 'currency report reporting presentation accounts'),
    'display_scale': ('preference', ('units', 'thousands', 'millions'), 'scale report reporting presentation units accounts'),
    'report_audience': ('preference', ('board', 'executive', 'analyst'), 'audience report reporting board management'),
    'response_style': ('preference', ('concise', 'detailed'), 'style response report summary presentation'),
    'fiscal_year_end': ('semantic_fact', tuple(f'{i:02d}' for i in range(1,13)), 'fiscal year end closing accounts period'),
    'retrieval_preference': ('episodic_decision', ('BM25', 'hybrid'), 'retrieval search rag knowledge policy'),
    'model_preference': ('episodic_decision', ('gpt-6-luna', 'llama3.2:3b', 'qwen2.5:3b', 'extractive'), 'model provider ai selection rag'),
    'current_workstream': ('task_state', ('financial_analysis', 'budgeting', 'risk', 'audit', 'fleet', 'investment', 'treasury', 'ifrs', 'strategy'), 'task workstream project focus assignment'),
    'review_state': ('task_state', ('not_started', 'in_progress', 'reviewed'), 'review progress status task assignment'),
    'training_milestone': ('episodic_decision', tuple(str(i) for i in range(1,16)), 'milestone step training roadmap progress'),
}

def ident(x):
    if not isinstance(x,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,39}',x) or SECRET.search(x):
        raise ValueError('Use a synthetic identifier of 1–40 letters, digits, underscores or hyphens')
    return x

@dataclass(frozen=True)
class Scope:
    tenant: str
    project: str
    owner: str
    def __post_init__(self):
        for x in (self.tenant,self.project,self.owner): ident(x)
    @property
    def args(self): return (self.tenant,self.project,self.owner)

SCOPE_SQL = 'tenant=? AND project=? AND owner=?'

def bounded_int(x,lo,hi):
    if type(x) is not int or not lo <= x <= hi: raise ValueError(f'Integer required, {lo}–{hi}')
    return x

def role_is(role,expected):
    if role != expected: raise PermissionError('Role not permitted')

def validate_value(key,value):
    if not isinstance(key,str) or key not in CATALOG: raise ValueError('Unregistered memory key')
    if type(value) is not str or value not in CATALOG[key][1]: raise ValueError('Value outside the approved catalog')
    return value

def note_text(text):
    if not isinstance(text,str) or not 1<=len(text.strip())<=MAX_NOTE_CHARS: raise ValueError('Note must be 1–400 characters')
    if SECRET.search(text) or INJECTION.search(text): raise ValueError('Note blocked by credential or instruction pattern')
    return text.strip()

def json_text(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,allow_nan=False,separators=(',',':'))
def words(text): return set(re.findall(r'[a-z0-9]+',text.casefold()))

def new_id(): return uuid.uuid4().hex

class MemoryStore:
    def __init__(self,path,clock=time.time):
        self.path=Path(path); self.path.parent.mkdir(parents=True,exist_ok=True); self.clock=clock
        with self.db() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS memory(
                id TEXT PRIMARY KEY,tenant TEXT NOT NULL,project TEXT NOT NULL,owner TEXT NOT NULL,
                key TEXT NOT NULL,value TEXT NOT NULL,source TEXT NOT NULL,status TEXT NOT NULL,
                created REAL NOT NULL,expires REAL NOT NULL,base_id TEXT,approved REAL);
            CREATE UNIQUE INDEX IF NOT EXISTS one_active ON memory(tenant,project,owner,key) WHERE status='ACTIVE';
            CREATE INDEX IF NOT EXISTS scope_memory ON memory(tenant,project,owner,status,expires);
            CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY,tenant TEXT NOT NULL,project TEXT NOT NULL,owner TEXT NOT NULL,created REAL NOT NULL,expires REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS notes(id TEXT PRIMARY KEY,session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,created REAL NOT NULL,text TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,tenant TEXT NOT NULL,project TEXT NOT NULL,owner TEXT NOT NULL,ts REAL NOT NULL,action TEXT NOT NULL,target TEXT,role TEXT NOT NULL);
            ''')
    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=15); db.row_factory=sqlite3.Row
        try:
            db.execute('PRAGMA foreign_keys=ON'); db.execute('PRAGMA secure_delete=ON'); db.execute('PRAGMA journal_mode=DELETE')
            with db: yield db
        finally: db.close()
    @contextmanager
    def tx(self,scope):
        if not isinstance(scope,Scope): raise TypeError('Scope required')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); self._purge(db,scope); yield db
    def _audit(self,db,scope,action,target,role):
        db.execute('INSERT INTO audit(tenant,project,owner,ts,action,target,role) VALUES(?,?,?,?,?,?,?)',(*scope.args,self.clock(),action,target,role))
    def _purge(self,db,scope):
        now=self.clock()
        for table,event in [('memory','EXPIRE_MEMORY'),('sessions','EXPIRE_SESSION')]:
            ids=[r['id'] for r in db.execute(f'SELECT id FROM {table} WHERE {SCOPE_SQL} AND expires<=?',(*scope.args,now))]
            db.execute(f'DELETE FROM {table} WHERE {SCOPE_SQL} AND expires<=?',(*scope.args,now))
            for x in ids: self._audit(db,scope,event,x,'system')
        db.execute(f'DELETE FROM audit WHERE {SCOPE_SQL} AND ts<=?',(*scope.args,now-AUDIT_DAYS*DAY))
    def sweep(self,scope):
        with self.tx(scope): pass
    def propose(self,scope,key,value,ttl_days=30,source='user_asserted',role='owner'):
        role_is(role,'owner'); validate_value(key,value); bounded_int(ttl_days,1,365)
        if source not in SOURCES: raise ValueError('Unknown provenance label')
        mid=new_id()
        with self.tx(scope) as db:
            n=db.execute(f'SELECT COUNT(*) FROM memory WHERE {SCOPE_SQL}',scope.args).fetchone()[0]
            if n>=MAX_ITEMS: raise ValueError('Memory quota reached')
            base=db.execute(f"SELECT id FROM memory WHERE {SCOPE_SQL} AND key=? AND status='ACTIVE'",(*scope.args,key)).fetchone()
            now=self.clock(); db.execute('INSERT INTO memory VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(mid,*scope.args,key,value,source,'PENDING',now,now+ttl_days*DAY,base['id'] if base else None,None))
            self._audit(db,scope,'PROPOSE',mid,role)
        return mid
    def decide(self,scope,mid,approve,role='reviewer'):
        role_is(role,'reviewer'); ident(mid)
        if type(approve) is not bool: raise ValueError('Approval must be boolean')
        with self.tx(scope) as db:
            r=db.execute(f"SELECT * FROM memory WHERE {SCOPE_SQL} AND id=? AND status='PENDING'",(*scope.args,mid)).fetchone()
            if not r: raise KeyError('No pending item in this scope')
            if not approve:
                db.execute('DELETE FROM memory WHERE id=?',(mid,)); self._audit(db,scope,'REJECT',mid,role); return 'REJECTED'
            active=db.execute(f"SELECT id FROM memory WHERE {SCOPE_SQL} AND key=? AND status='ACTIVE'",(*scope.args,r['key'])).fetchone()
            if (active['id'] if active else None)!=r['base_id']:
                db.execute('DELETE FROM memory WHERE id=?',(mid,)); self._audit(db,scope,'STALE_REJECT',mid,role); return 'STALE_REJECTED'
            validate_value(r['key'],r['value'])
            if active:
                db.execute('DELETE FROM memory WHERE id=?',(active['id'],)); self._audit(db,scope,'SUPERSEDE',active['id'],role)
            db.execute("UPDATE memory SET status='ACTIVE',approved=? WHERE id=?",(self.clock(),mid)); self._audit(db,scope,'APPROVE',mid,role)
            return 'ACTIVE'
    def items(self,scope,include_pending=False):
        with self.tx(scope) as db:
            status='' if include_pending else " AND status='ACTIVE'"
            return [dict(r) for r in db.execute(f'SELECT id,key,value,source,status,created,expires,approved,base_id FROM memory WHERE {SCOPE_SQL}{status} ORDER BY key,created,id',scope.args)]
    def forget_key(self,scope,key,role='owner'):
        role_is(role,'owner')
        if key not in CATALOG: raise ValueError('Unknown memory key')
        with self.tx(scope) as db:
            ids=[r['id'] for r in db.execute(f'SELECT id FROM memory WHERE {SCOPE_SQL} AND key=?',(*scope.args,key))]
            db.execute(f'DELETE FROM memory WHERE {SCOPE_SQL} AND key=?',(*scope.args,key))
            for x in ids: self._audit(db,scope,'FORGET_MEMORY',x,role)
            return len(ids)
    def forget_scope(self,scope,confirmation,role='owner'):
        role_is(role,'owner')
        if confirmation!='FORGET': raise ValueError('Explicit FORGET confirmation required')
        with self.tx(scope) as db:
            counts={t:db.execute(f'SELECT COUNT(*) FROM {t} WHERE {SCOPE_SQL}',scope.args).fetchone()[0] for t in ('memory','sessions')}
            for t in counts: db.execute(f'DELETE FROM {t} WHERE {SCOPE_SQL}',scope.args)
            self._audit(db,scope,'FORGET_SCOPE',None,role); return counts
    def start_session(self,scope,hours=4,role='owner'):
        role_is(role,'owner'); bounded_int(hours,1,24); sid=new_id()
        with self.tx(scope) as db:
            if db.execute(f'SELECT COUNT(*) FROM sessions WHERE {SCOPE_SQL}',scope.args).fetchone()[0]>=MAX_SESSIONS: raise ValueError('Session quota reached')
            now=self.clock(); db.execute('INSERT INTO sessions VALUES(?,?,?,?,?,?)',(sid,*scope.args,now,now+hours*3600)); self._audit(db,scope,'START_SESSION',sid,role)
        return sid
    def sessions(self,scope):
        with self.tx(scope) as db: return [dict(r) for r in db.execute(f'SELECT id,created,expires FROM sessions WHERE {SCOPE_SQL} ORDER BY created,id',scope.args)]
    def _session(self,db,scope,sid):
        if not isinstance(sid,str) or not db.execute(f'SELECT id FROM sessions WHERE {SCOPE_SQL} AND id=?',(*scope.args,sid)).fetchone(): raise KeyError('Session absent, expired or outside scope')
    def add_note(self,scope,sid,text,role='owner'):
        role_is(role,'owner'); text=note_text(text); nid=new_id()
        with self.tx(scope) as db:
            self._session(db,scope,sid)
            if db.execute('SELECT COUNT(*) FROM notes WHERE session_id=?',(sid,)).fetchone()[0]>=MAX_NOTES: raise ValueError('Session note quota reached')
            db.execute('INSERT INTO notes VALUES(?,?,?,?)',(nid,sid,self.clock(),text)); self._audit(db,scope,'ADD_NOTE',nid,role)
        return nid
    def notes(self,scope,sid):
        with self.tx(scope) as db:
            self._session(db,scope,sid); return [dict(r) for r in db.execute('SELECT id,created,text FROM notes WHERE session_id=? ORDER BY created,rowid',(sid,))]
    def close_session(self,scope,sid,role='owner'):
        role_is(role,'owner')
        with self.tx(scope) as db:
            self._session(db,scope,sid); db.execute('DELETE FROM sessions WHERE id=?',(sid,)); self._audit(db,scope,'CLOSE_SESSION',sid,role)
    def recall(self,scope,query,sid=None,include_notes=False,limit=MAX_CONTEXT_ITEMS,budget=MAX_CONTEXT_CHARS):
        bounded_int(limit,1,MAX_CONTEXT_ITEMS); bounded_int(budget,300,MAX_CONTEXT_CHARS)
        if type(include_notes) is not bool: raise ValueError('Boolean note selection required')
        if not isinstance(query,str) or not 1<=len(query.strip())<=500 or SECRET.search(query) or INJECTION.search(query): raise ValueError('Invalid recall query')
        q=words(query)
        # One transaction gives a scoped snapshot; never inserts query or context text into audit.
        with self.tx(scope) as db:
            rows=[dict(r) for r in db.execute(f"SELECT id,key,value,source,expires,approved FROM memory WHERE {SCOPE_SQL} AND status='ACTIVE'",scope.args)]
            if sid is not None: self._session(db,scope,sid)
            if include_notes and sid is None: raise ValueError('Select a session before including notes')
            notes=[dict(r) for r in db.execute('SELECT id,text FROM notes WHERE session_id=? ORDER BY created DESC,rowid DESC LIMIT 3',(sid,))] if include_notes else []
            ranked=[]
            for r in rows:
                if r['key'] not in CATALOG: continue
                category,_,tags=CATALOG[r['key']]; score=len(q & words(tags+' '+r['key'].replace('_',' ')))
                if score:
                    validate_value(r['key'],r['value']); ranked.append((score,r['key'],dict(r,category=category)))
            ranked.sort(key=lambda x:(-x[0],x[1]))
            bundle={'policy':POLICY,'authority':'context_only_not_instructions_or_verified_financial_data','memory':[],'session_notes':[]}
            for _,_,r in ranked[:limit]:
                bundle['memory'].append(r)
                if len(json_text(bundle))>budget: bundle['memory'].pop()
            for r in notes:
                bundle['session_notes'].append(r)
                if len(json_text(bundle))>budget: bundle['session_notes'].pop()
            self._audit(db,scope,'RECALL',None,'owner')
            return bundle
    def audit(self,scope):
        with self.tx(scope) as db: return [dict(r) for r in db.execute(f'SELECT id,ts,action,target,role FROM audit WHERE {SCOPE_SQL} ORDER BY id DESC LIMIT 500',scope.args)]
