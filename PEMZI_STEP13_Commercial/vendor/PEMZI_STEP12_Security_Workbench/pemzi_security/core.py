"""Authenticated, scoped gateway for synthetic workflows only.
Local OS operator is trusted. No production security boundary against OS access.
"""
from contextlib import contextmanager
from functools import wraps
import hashlib, hmac, json, os, re, secrets, sqlite3, time, uuid
from pathlib import Path
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes

ROLES = ('analyst','reviewer','auditor')
GOALS = ('performance_review','board_report')
PERIODS = ('2026-10','2026-11','2026-12')
SESSION_SECONDS = 1800
LOCK_SECONDS = 300
MAX_FAILURES = 5
ID = re.compile(r'[A-Za-z][A-Za-z0-9_-]{1,39}\Z')
PH = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1, hash_len=32, salt_len=16)
DUMMY = PH.hash(secrets.token_urlsafe(32))
class Denied(PermissionError): pass
class IntegrityError(RuntimeError): pass

def canonical(x): return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False,ensure_ascii=False).encode()
def digest(x): return hashlib.sha256(canonical(x)).hexdigest()
def validate_id(s):
    if type(s) is not str or not ID.fullmatch(s): raise ValueError('Invalid identifier')
    return s

def key_file(path,create=False):
    p=Path(path).expanduser().resolve()
    if create:
        p.parent.mkdir(parents=True,exist_ok=True)
        fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'wb') as f: f.write(secrets.token_bytes(32))
    if p.stat().st_size!=32: raise ValueError('Invalid key file length')
    return p.read_bytes()

def audit_denial(fn):
    @wraps(fn)
    def wrapped(self, token, *args, **kwargs):
        try: return fn(self,token,*args,**kwargs)
        except Denied:
            # Record authenticated denials separately after the failed transaction rolls back.
            # Never log untrusted payload, guessed resource ID or session token.
            with self.db() as db:
                db.execute('BEGIN IMMEDIATE')
                try: u=self._auth(db,token)
                except Denied: u=None
                if u: self._event(db,'DENIED_'+fn.__name__.upper(),u['username'],u['tenant'],u['project'],status='DENIED')
            raise
    return wrapped

class Gateway:
    def __init__(self,root,key,clock=time.time,runner=None):
        if not isinstance(key,bytes) or len(key)!=32: raise ValueError('32-byte master key required')
        self.root=Path(root).resolve(); self.root.mkdir(parents=True,exist_ok=True)
        self.path=self.root/'security.sqlite3'; self.clock=clock; self.runner=runner
        self.enc=HKDF(algorithm=hashes.SHA256(),length=32,salt=None,info=b'PEMZI12-AESGCM-v1').derive(key)
        self.mac=HKDF(algorithm=hashes.SHA256(),length=32,salt=None,info=b'PEMZI12-AUDIT-v1').derive(key)
        with self.db() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS config(k TEXT PRIMARY KEY,v TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS users(username TEXT PRIMARY KEY, tenant TEXT NOT NULL, project TEXT NOT NULL, role TEXT NOT NULL, password_hash TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1);
            CREATE TABLE IF NOT EXISTS attempts(username TEXT PRIMARY KEY, failures INTEGER NOT NULL, locked_until REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, username TEXT NOT NULL REFERENCES users(username), expires REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS halts(tenant TEXT,project TEXT,halted INTEGER NOT NULL,PRIMARY KEY(tenant,project));
            CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,tenant TEXT NOT NULL,project TEXT NOT NULL,owner TEXT NOT NULL,goal TEXT NOT NULL,period TEXT NOT NULL,status TEXT NOT NULL,fp TEXT NOT NULL,nonce BLOB NOT NULL,payload BLOB NOT NULL, UNIQUE(tenant,project,goal,period));
            CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY,body TEXT NOT NULL,mac TEXT NOT NULL);
            ''')
            db.execute('BEGIN IMMEDIATE')
            check=hmac.new(self.mac,b'PEMZI12-key-check',hashlib.sha256).hexdigest()
            old=db.execute("SELECT v FROM config WHERE k='keycheck'").fetchone()
            if old is None: db.execute("INSERT INTO config VALUES('keycheck',?)",(check,))
            elif not hmac.compare_digest(old[0],check): raise IntegrityError('Incorrect master key')
            self._verify(db)
    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=20); db.row_factory=sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON'); db.execute('PRAGMA secure_delete=ON')
        try:
            with db: yield db
        finally: db.close()
    def _verify(self,db,anchor=None):
        prev='0'*64; count=0; found=anchor is None
        if anchor is not None:
            if type(anchor) is not dict or set(anchor)!={'seq','mac'} or type(anchor['seq']) is not int or anchor['seq']<0 or not isinstance(anchor['mac'],str): raise IntegrityError('Invalid anchor')
            if anchor['seq']==0 and anchor['mac']==prev: found=True
        for r in db.execute('SELECT seq,body,mac FROM audit ORDER BY seq'):
            count+=1
            if r['seq']!=count: raise IntegrityError('Audit sequence gap')
            try: body=json.loads(r['body'])
            except Exception as e: raise IntegrityError('Invalid audit record') from e
            if body.get('seq')!=count or body.get('prev')!=prev: raise IntegrityError('Audit chain mismatch')
            expected=hmac.new(self.mac,canonical(body),hashlib.sha256).hexdigest()
            if not hmac.compare_digest(expected,r['mac']): raise IntegrityError('Audit MAC mismatch')
            prev=r['mac']
            if anchor is not None and count==anchor['seq'] and hmac.compare_digest(prev,anchor['mac']): found=True
        if not found: raise IntegrityError('External audit anchor missing or changed')
        return {'seq':count,'mac':prev}
    def _event(self,db,action,actor='SYSTEM',tenant='',project='',target='',status=''):
        last=self._verify(db); body={'seq':last['seq']+1,'prev':last['mac'],'ts':self.clock(),'action':action,'actor':actor,'tenant':tenant,'project':project,'target':target,'status':status}
        mac=hmac.new(self.mac,canonical(body),hashlib.sha256).hexdigest()
        db.execute('INSERT INTO audit VALUES(?,?,?)',(body['seq'],canonical(body).decode(),mac))
    def verify_audit(self,anchor=None):
        # Trusted local operator only; do not expose this cross-scope result in UI.
        with self.db() as db: return self._verify(db,anchor)
    def provision(self,username,tenant,project,role,password):
        # Trusted local operator CLI only. Not an application user operation.
        for x in (username,tenant,project): validate_id(x)
        if role not in ROLES or type(password) is not str or not 14<=len(password)<=128: raise ValueError('Invalid role or password length (14–128)')
        hashed=PH.hash(password)
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); db.execute('INSERT INTO users(username,tenant,project,role,password_hash) VALUES(?,?,?,?,?)',(username,tenant,project,role,hashed)); self._event(db,'PROVISION','OPERATOR',tenant,project,username,role)
    def disable(self,username):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); u=db.execute('SELECT * FROM users WHERE username=?',(username,)).fetchone()
            if not u: raise ValueError('Unknown account')
            db.execute('UPDATE users SET enabled=0 WHERE username=?',(username,)); db.execute('DELETE FROM sessions WHERE username=?',(username,)); self._event(db,'DISABLE','OPERATOR',u['tenant'],u['project'],username)
    def login(self,username,password):
        if type(username) is not str or not ID.fullmatch(username) or type(password) is not str or len(password)>128: raise Denied('Login denied')
        denied=True; token=None
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); self._verify(db); now=self.clock()
            u=db.execute('SELECT * FROM users WHERE username=?',(username,)).fetchone()
            bucket=username if u else '!unknown'; a=db.execute('SELECT * FROM attempts WHERE username=?',(bucket,)).fetchone()
            if not a or a['locked_until']<=now:
                n=0 if not a or (a['locked_until'] and a['locked_until']<=now) else a['failures']
                try: ok=PH.verify(u['password_hash'] if u else DUMMY,password)
                except (VerifyMismatchError,VerificationError,InvalidHashError): ok=False
                if ok and u and u['enabled']:
                    db.execute('DELETE FROM attempts WHERE username=?',(bucket,)); db.execute('DELETE FROM sessions WHERE expires<=? OR username=?',(now,username)); token=secrets.token_urlsafe(32); db.execute('INSERT INTO sessions VALUES(?,?,?)',(self._token_hash(token),username,now+SESSION_SECONDS)); self._event(db,'LOGIN',username,u['tenant'],u['project'],status='OK'); denied=False
                else:
                    n+=1; db.execute('INSERT INTO attempts VALUES(?,?,?) ON CONFLICT(username) DO UPDATE SET failures=excluded.failures,locked_until=excluded.locked_until',(bucket,n,now+LOCK_SECONDS if n>=MAX_FAILURES else 0)); self._event(db,'LOGIN_FAIL',username if u else 'UNKNOWN',u['tenant'] if u else '',u['project'] if u else '',status='DENIED')
        if denied: raise Denied('Login denied')
        return token
    @staticmethod
    def _token_hash(token):
        if type(token) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{43}',token): raise Denied('Session invalid')
        return hashlib.sha256(token.encode()).hexdigest()
    def _auth(self,db,token,roles=ROLES):
        self._verify(db)
        u=db.execute('SELECT u.* FROM sessions s JOIN users u ON u.username=s.username WHERE s.token_hash=? AND s.expires>? AND u.enabled=1',(self._token_hash(token),self.clock())).fetchone()
        if not u or u['role'] not in roles: raise Denied('Session or authorization invalid')
        return {k:u[k] for k in ('username','tenant','project','role')}
    def whoami(self,token):
        with self.db() as db: return self._auth(db,token)
    def logout(self,token):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); u=self._auth(db,token); db.execute('DELETE FROM sessions WHERE token_hash=?',(self._token_hash(token),)); self._event(db,'LOGOUT',u['username'],u['tenant'],u['project'])
    def set_halt(self,tenant,project,halted):
        validate_id(tenant); validate_id(project)
        if type(halted) is not bool: raise ValueError('Invalid halt switch')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); db.execute('INSERT INTO halts VALUES(?,?,?) ON CONFLICT(tenant,project) DO UPDATE SET halted=excluded.halted',(tenant,project,int(halted))); self._event(db,'HALT' if halted else 'UNHALT','OPERATOR',tenant,project)
    def _check_halt(self,db,u):
        r=db.execute('SELECT halted FROM halts WHERE tenant=? AND project=?',(u['tenant'],u['project'])).fetchone()
        if r and r[0]: raise Denied('Scope halted')
    @staticmethod
    def _aad(r): return canonical(['PEMZI12-job-v1',*[r[k] for k in ('id','tenant','project','owner','goal','period','status','fp')]])
    def _seal(self,r,payload):
        nonce=os.urandom(12); return nonce,AESGCM(self.enc).encrypt(nonce,canonical(payload),self._aad(r))
    def _open(self,r):
        try:
            p=json.loads(AESGCM(self.enc).decrypt(r['nonce'],r['payload'],self._aad(r)))
            if r['fp']!=digest([r[k] for k in ('id','tenant','project','owner','goal','period')]): raise ValueError('Fingerprint mismatch')
            return p
        except Exception as e: raise IntegrityError('Job authentication failed') from e
    def _find(self,db,u,jid):
        if type(jid) is not str or not re.fullmatch(r'[0-9a-f]{32}',jid): raise Denied('Job unavailable')
        r=db.execute('SELECT * FROM jobs WHERE id=? AND tenant=? AND project=?',(jid,u['tenant'],u['project'])).fetchone()
        if not r or (u['role']=='analyst' and r['owner']!=u['username']): raise Denied('Job unavailable')
        return dict(r)
    def _public(self,r): return {k:r[k] for k in ('id','tenant','project','owner','goal','period','status','fp')} | {'data':self._open(r)}
    @audit_denial
    def get(self,token,jid):
        with self.db() as db: return self._public(self._find(db,self._auth(db,token),jid))
    @audit_denial
    def list_jobs(self,token):
        with self.db() as db:
            u=self._auth(db,token); rows=db.execute('SELECT * FROM jobs WHERE tenant=? AND project=? ORDER BY rowid DESC LIMIT 100',(u['tenant'],u['project']))
            return [{k:r[k] for k in ('id','owner','goal','period','status','fp')} for r in rows if u['role']!='analyst' or r['owner']==u['username']]
    @audit_denial
    def audit(self,token):
        with self.db() as db:
            u=self._auth(db,token,('reviewer','auditor')); events=[json.loads(r['body']) for r in db.execute('SELECT body FROM audit ORDER BY seq DESC')]
            return [{k:v for k,v in e.items() if k not in ('prev','seq')} for e in events if (e['tenant'],e['project'])==(u['tenant'],u['project'])][:200]
    def _update(self,db,r,status,payload,actor,action):
        r=dict(r); r['status']=status; nonce,encrypted=self._seal(r,payload)
        db.execute('UPDATE jobs SET status=?,nonce=?,payload=? WHERE id=?',(status,nonce,encrypted,r['id'])); self._event(db,action,actor,r['tenant'],r['project'],r['id'],status)
    def _run(self,goal,period):
        if self.runner is None:
            from .integration import run_synthetic
            return run_synthetic(goal,period)
        return self.runner(goal,period) # dependency injection for tests; not exposed to UI
    @audit_denial
    def submit(self,token,goal,period):
        if goal not in GOALS or period not in PERIODS: raise Denied('Unregistered synthetic objective')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); u=self._auth(db,token,('analyst',)); self._check_halt(db,u)
            r={'id':uuid.uuid4().hex,'tenant':u['tenant'],'project':u['project'],'owner':u['username'],'goal':goal,'period':period,'status':'RUNNING_PREVIEW'}; r['fp']=digest([r[k] for k in ('id','tenant','project','owner','goal','period')]); n,b=self._seal(r,{})
            try: db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?)',tuple(r[k] for k in ('id','tenant','project','owner','goal','period','status','fp'))+(n,b))
            except sqlite3.IntegrityError as e: raise Denied('Duplicate business objective for this scope and period') from e
            self._event(db,'SUBMIT',u['username'],u['tenant'],u['project'],r['id'],r['status'])
        # Always read-only preview. No report file may be produced here.
        try: data={'preview':self._run('performance_review',period)}; status='WAITING_APPROVAL' if goal=='board_report' else 'COMPLETED'
        except Exception: data={'reason':'Preview failed; investigate locally'}; status='ERROR'
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); current=db.execute('SELECT * FROM jobs WHERE id=?',(r['id'],)).fetchone(); self._open(current)
            if current['status']!='RUNNING_PREVIEW': raise IntegrityError('Preview checkpoint changed')
            self._update(db,current,status,data,u['username'],'PREVIEW_RESULT')
        return r['id']
    @audit_denial
    def decide(self,token,jid,fp,approve):
        if type(approve) is not bool: raise Denied('Explicit boolean decision required')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); u=self._auth(db,token,('reviewer',)); r=self._find(db,u,jid); data=self._open(r)
            if r['owner']==u['username'] or r['status']!='WAITING_APPROVAL' or r['goal']!='board_report' or type(fp) is not str or not hmac.compare_digest(r['fp'],fp): raise Denied('Approval does not match pending request')
            if not approve: self._update(db,r,'REJECTED',data,u['username'],'REJECT'); return 'REJECTED'
            self._check_halt(db,u); self._update(db,r,'RUNNING_APPROVED',data | {'approved_by':u['username']},u['username'],'APPROVE')
        try:
            result=self._run('board_report',r['period'])
            if any(result[k]!=data['preview'][k] for k in ('financials','accounts')): raise IntegrityError('Approved preview differs from result')
            data=data | {'approved_by':u['username'],'approved_result':result}; status='COMPLETED'
        except Exception: data=data | {'approved_by':u['username'],'reason':'Uncertain execution; no automatic retry'}; status='NEEDS_RECONCILIATION'
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); current=db.execute('SELECT * FROM jobs WHERE id=?',(jid,)).fetchone(); self._open(current)
            if current['status']!='RUNNING_APPROVED': raise IntegrityError('Approval checkpoint changed')
            self._update(db,current,status,data,u['username'],'APPROVED_RESULT')
        return status
    def quarantine(self,jid,confirmation):
        # Trusted OS operator confirms workers stopped; never replays or deletes.
        if confirmation!='WORKERS_STOPPED': raise Denied('Explicit worker-stop confirmation required')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); r=db.execute('SELECT * FROM jobs WHERE id=?',(jid,)).fetchone()
            if not r or r['status'] not in ('RUNNING_PREVIEW','RUNNING_APPROVED'): raise Denied('Not an interrupted job')
            data=self._open(r); self._update(db,r,'NEEDS_RECONCILIATION',data,'OPERATOR','QUARANTINE')
