"""Local single-user approval lab. SQLite request ledger; no arbitrary code or SQL."""
import hashlib,json,sqlite3,uuid
from pathlib import Path
from datetime import datetime,timezone
from contextlib import contextmanager
from .registry import REGISTRY

VERSION='tool-policy-v1'
def canonical(value): return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False,ensure_ascii=False)
def digest(value): return hashlib.sha256(canonical(value).encode()).hexdigest()
def now(): return datetime.now(timezone.utc).isoformat()
def parse(raw):
    if not isinstance(raw,str) or len(raw)>50000: raise ValueError('Invalid argument envelope')
    def pairs(xs):
        d={}
        for k,v in xs:
            if k in d: raise ValueError('Duplicate JSON key')
            d[k]=v
        return d
    def bad(_): raise ValueError('Nonfinite JSON value')
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=bad)

class Engine:
    def __init__(self,root):
        self.root=Path(root).resolve(); self.root.mkdir(parents=True,exist_ok=True); self.path=self.root/'tools.sqlite3'
        with self.db() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS calls(id TEXT PRIMARY KEY, ts TEXT, tool TEXT, args TEXT, fingerprint TEXT, actor TEXT, origin TEXT, status TEXT, result TEXT, reason TEXT, reviewer TEXT);
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, ts TEXT, call_id TEXT, action TEXT, detail TEXT);''')
    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=20); db.row_factory=sqlite3.Row
        try:
            with db: yield db
        finally: db.close()
    def event(self,db,cid,action,detail): db.execute('INSERT INTO events(ts,call_id,action,detail) VALUES(?,?,?,?)',(now(),cid,action,detail))
    def get(self,cid):
        with self.db() as db: r=db.execute('SELECT * FROM calls WHERE id=?',(cid,)).fetchone()
        if r is None: raise KeyError('Unknown request')
        d=dict(r)
        for k in ('args','result'):
            if d[k] is not None: d[k]=json.loads(d[k])
        return d
    def history(self):
        with self.db() as db: return [dict(x) for x in db.execute('SELECT id,ts,tool,actor,origin,status,reason,reviewer FROM calls ORDER BY ts DESC LIMIT 500')]
    def events(self):
        with self.db() as db: return [dict(x) for x in db.execute('SELECT * FROM events ORDER BY id DESC LIMIT 1000')]
    def submit(self,tool,args,actor='analyst',origin='manual',expected=None):
        cid=uuid.uuid4().hex; status='DENIED'; reason=''; clean=None; name=tool if isinstance(tool,str) and tool in REGISTRY else '[unknown]'
        actor=actor if actor in ('analyst','reviewer','viewer') else '[invalid]'; origin=origin if origin in ('manual','mock','faulty','openai','ollama') else '[invalid]'
        try:
            if actor!='analyst' or origin=='[invalid]': raise PermissionError('Role cannot request tools')
            if name not in REGISTRY: raise PermissionError('Tool not registered')
            clean=REGISTRY[name].schema.model_validate(args).model_dump(mode='json')
            if expected is not None:
                en,ea=expected
                if name!=en or clean!=REGISTRY[en].schema.model_validate(ea).model_dump(mode='json'): raise PermissionError('Proposal differs from approved synthetic task')
            status='PENDING_APPROVAL' if REGISTRY[name].approval else 'READY'; reason='Validated'
        except Exception as e:
            clean=None; reason='Request blocked ('+type(e).__name__+')'
        fp=digest([VERSION,name,clean,actor,origin]);
        with self.db() as db:
            db.execute('INSERT INTO calls VALUES(?,?,?,?,?,?,?,?,?,?,?)',(cid,now(),name,canonical(clean) if clean is not None else None,fp,actor,origin,status,None,reason,None)); self.event(db,cid,status,reason)
        if status=='READY': return self._execute(cid,'READY')
        return self.get(cid)
    def decide(self,cid,reviewer,approve):
        # UI roles are simulated, not authenticated identities.
        if reviewer!='reviewer' or type(approve) is not bool: raise PermissionError('Reviewer role required')
        if approve: return self._execute(cid,'PENDING_APPROVAL',reviewer)
        with self.db() as db:
            r=db.execute('UPDATE calls SET status=?,reviewer=?,reason=? WHERE id=? AND status=?',('REJECTED',reviewer,'Human declined',cid,'PENDING_APPROVAL'))
            if r.rowcount!=1: raise ValueError('Not a pending request')
            self.event(db,cid,'REJECTED','Human declined')
        return self.get(cid)
    def _execute(self,cid,prior,reviewer=None):
        # Atomic state transition prevents concurrent approval or replay.
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); r=db.execute('SELECT * FROM calls WHERE id=?',(cid,)).fetchone()
            if r is None or r['status']!=prior: raise ValueError('Request is not executable')
            tool=r['tool']; args=json.loads(r['args']); spec=REGISTRY[tool]
            if spec.approval!=(prior=='PENDING_APPROVAL') or (spec.approval and reviewer!='reviewer'): raise PermissionError('Approval required')
            if digest([VERSION,tool,args,r['actor'],r['origin']])!=r['fingerprint']: raise ValueError('Request fingerprint mismatch')
            db.execute('UPDATE calls SET status=?,reviewer=? WHERE id=?',('EXECUTING',reviewer,cid)); self.event(db,cid,'EXECUTING','Approved' if reviewer else 'Read-only execution')
        result=None
        try:
            result=spec.handler(spec.schema.model_validate(args))
            canonical(result)
            if spec.approval:
                # Fixed directory + generated name, no user or model supplied path.
                folder=self.root/'reports'; folder.mkdir(exist_ok=True)
                if folder.is_symlink() or folder.resolve().parent!=self.root: raise ValueError('Unsafe report directory')
                filename=folder/f'{cid}.md'
                content=f"# PEMZI fictional management accounts — {result['period']}\n\nAmounts: NGN million. Synthetic data only.\n\n| Metric | Value |\n|---|---:|\n"
                for key in ('revenue','expense','budget_revenue','budget_expense'): content+=f'| {key} | {result[key]:,.2f} |\n'
                content+=f"| Operating profit | {result['revenue']-result['expense']:,.2f} |\n"
                with filename.open('x',encoding='utf-8',newline='\n') as out: out.write(content)
                result=result | {'report':f'reports/{cid}.md','sha256':hashlib.sha256(content.encode()).hexdigest()}
            status='EXECUTED'; reason='Deterministic result; professional review required'
        except Exception as e:
            result=None; status='ERROR'; reason='Execution failed ('+type(e).__name__+')'
        with self.db() as db:
            db.execute('UPDATE calls SET status=?,result=?,reason=? WHERE id=?',(status,canonical(result) if result is not None else None,reason,cid)); self.event(db,cid,status,reason)
        return self.get(cid)
