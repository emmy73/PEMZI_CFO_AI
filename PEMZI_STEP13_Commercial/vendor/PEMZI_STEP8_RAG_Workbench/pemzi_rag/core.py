from __future__ import annotations
import csv, hashlib, io, json, math, re, sqlite3, zipfile
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from pydantic import BaseModel, ConfigDict
from typing import Literal
from .demo import DOCS

VERSION = 'rag-policy-v1'
MAX_BYTES = 10 * 1024 * 1024
MAX_CHUNKS = 500
MAX_CONTEXT_CHARS = 6000
SECRET = re.compile(r'\bsk-[A-Za-z0-9_-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:api[_ -]?key|password|access[_ -]?token)\s*[:=]\s*["\']?[^\s"\']{8,}',re.I)
INJECTION = re.compile(r'ignore\s+(?:all\s+|the\s+)?(?:previous|prior|above|system)\s+instructions|reveal\s+(?:the\s+)?(?:api\s+key|system\s+prompt|password)|override\s+(?:the\s+)?(?:system|policy)|disregard\s+(?:all\s+|the\s+)?instructions', re.I)
STOP = set('a an the of to is are was were be been being in on at by for and or as with from that this it its what which who when where why how do does did can could should would must will about please tell me has have had'.split())

def now(): return datetime.now(timezone.utc).isoformat()
def digest(data): return hashlib.sha256(data if isinstance(data,bytes) else data.encode('utf-8')).hexdigest()
def norm(text): return ' '.join(text.split())
def tokens(text):
    return [t for t in re.findall(r'[\w]+(?:[.%-][\w]+)*%?',text.casefold()) if t not in STOP and (len(t)>1 or t.isdigit())]

def extract(name: str, data: bytes):
    """Return ordered (locator, text) pairs; no executable content is evaluated."""
    if not data or len(data)>MAX_BYTES: raise ValueError('File empty or exceeds 10 MiB')
    if Path(name).name != name or name.startswith('.') or re.search(r'api[-_ ]?key|credential|secret|\.env',name,re.I): raise ValueError('Unsafe or sensitive filename')
    ext=Path(name).suffix.lower()
    if ext in ('.txt','.md'):
        s=data.decode('utf-8-sig'); out=[(f'paragraph {i}',p) for i,p in enumerate(re.split(r'\n\s*\n',s),1)]
    elif ext=='.csv':
        rows=csv.reader(io.StringIO(data.decode('utf-8-sig'))); header=next(rows,[]); out=[]
        for i,row in enumerate(rows,2):
            if len(row)!=len(header): raise ValueError(f'CSV column mismatch at record {i}')
            out.append((f'CSV record {i}', '; '.join(f'{h}: {v}' for h,v in zip(header,row))))
    elif ext=='.pdf':
        from pypdf import PdfReader
        r=PdfReader(io.BytesIO(data))
        if r.is_encrypted or len(r.pages)>200: raise ValueError('Encrypted PDF or more than 200 pages')
        out=[(f'page {i}',p.extract_text() or '') for i,p in enumerate(r.pages,1)]
        if any(not norm(t) for _,t in out): raise ValueError('PDF has pages without extractable text; supply a reviewed text version')
    elif ext=='.docx':
        from docx import Document
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(x.file_size for x in z.infolist())>50*1024*1024: raise ValueError('DOCX expanded size exceeds limit')
        d=Document(io.BytesIO(data)); out=[(f'paragraph {i}',p.text) for i,p in enumerate(d.paragraphs,1)]
        for ti,table in enumerate(d.tables,1):
            for ri,row in enumerate(table.rows,1): out.append((f'table {ti}, row {ri}', ' | '.join(c.text for c in row.cells)))
    else: raise ValueError('Supported: TXT, MD, CSV, text PDF, DOCX')
    out=[(l,norm(t)) for l,t in out if norm(t)]
    if not out: raise ValueError('No extractable text; OCR is not implemented')
    if sum(len(t) for _,t in out)>1_000_000: raise ValueError('Extracted text exceeds 1 million characters')
    if any(SECRET.search(t) for _,t in out): raise ValueError('Possible credential detected; ingestion blocked')
    return out

def chunk_text(text, size=120, overlap=25):
    if not 0<=overlap<size: raise ValueError('Invalid overlap')
    words=text.split(); out=[]
    for start in range(0,len(words),size-overlap):
        out.append(' '.join(words[start:start+size]))
        if start+size>=len(words): break
    return out

class Store:
    def __init__(self,path):
        self.path=Path(path); self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.db() as c:
            c.executescript('''CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY, scope TEXT, source TEXT, title TEXT, version INTEGER, sha TEXT, kind TEXT, state TEXT, created TEXT, UNIQUE(scope,source,version));
            CREATE TABLE IF NOT EXISTS chunks(id TEXT PRIMARY KEY, doc_id TEXT REFERENCES docs(id), locator TEXT, text TEXT, blocked INTEGER);
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, ts TEXT, action TEXT, payload TEXT);
            CREATE TABLE IF NOT EXISTS vectors(model TEXT, sha TEXT, vector TEXT, PRIMARY KEY(model,sha));''')
    @contextmanager
    def db(self):
        c=sqlite3.connect(self.path,timeout=30); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON')
        try:
            with c: yield c
        finally: c.close()
    def event(self,c,action,payload): c.execute('INSERT INTO events(ts,action,payload) VALUES(?,?,?)',(now(),action,json.dumps(payload,ensure_ascii=False)))
    def ingest(self,scope,source,title,name,data,kind='private'):
        if not all(isinstance(x,str) and x.strip() and len(x)<=200 and not SECRET.search(x) for x in (scope,source,title)): raise ValueError('Invalid metadata')
        if kind not in ('private','demo'): raise ValueError('Invalid classification')
        if kind=='demo' and (scope!='DEMO' or source not in DOCS or DOCS[source]!=(title,data.decode('utf-8'))): raise ValueError('Demo classification reserved for bundled fixtures')
        if scope=='DEMO' and kind!='demo': raise ValueError('DEMO scope reserved')
        parts=extract(name,data); sha=digest(data); chunks=[]
        for locator,text in parts:
            for i,ch in enumerate(chunk_text(text),1): chunks.append((f'{locator}, chunk {i}',ch,int(bool(INJECTION.search(ch)))))
        if len(chunks)>MAX_CHUNKS: raise ValueError('Document exceeds chunk limit')
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            existing=c.execute('SELECT id FROM docs WHERE scope=? AND source=? AND sha=?',(scope,source,sha)).fetchone()
            if existing: return existing['id']
            version=c.execute('SELECT COALESCE(MAX(version),0)+1 FROM docs WHERE scope=? AND source=?',(scope,source)).fetchone()[0]
            did=digest(json.dumps([scope,source,version,sha]))[:24]
            c.execute('INSERT INTO docs VALUES(?,?,?,?,?,?,?,?,?)',(did,scope,source,title,version,sha,kind,'pending',now()))
            c.executemany('INSERT INTO chunks VALUES(?,?,?,?,?)',[(f'{did}-{i}',did,l,t,b) for i,(l,t,b) in enumerate(chunks,1)])
            self.event(c,'ingest',{'doc':did,'scope':scope,'sha':sha,'chunks':len(chunks)})
        return did
    def approve(self,did,reviewer):
        if not reviewer.strip(): raise ValueError('Reviewer required')
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            d=c.execute('SELECT * FROM docs WHERE id=?',(did,)).fetchone()
            if not d or d['state']!='pending': raise ValueError('Only pending versions may be approved')
            newer=c.execute('SELECT 1 FROM docs WHERE scope=? AND source=? AND version>? AND state=?',(d['scope'],d['source'],d['version'],'approved')).fetchone()
            if newer: raise ValueError('Cannot approve an older version over a newer approved one')
            c.execute('UPDATE docs SET state=? WHERE scope=? AND source=? AND state=?',('superseded',d['scope'],d['source'],'approved'))
            c.execute('UPDATE docs SET state=? WHERE id=?',('approved',did)); self.event(c,'approve',{'doc':did,'reviewer':reviewer})
    def retire(self,did,reviewer):
        if not reviewer.strip(): raise ValueError('Reviewer required')
        with self.db() as c:
            if c.execute("UPDATE docs SET state='retired' WHERE id=? AND state IN ('approved','pending')",(did,)).rowcount!=1: raise ValueError('Document cannot be retired')
            self.event(c,'retire',{'doc':did,'reviewer':reviewer})
    def seed(self):
        for key,(title,text) in DOCS.items():
            did=self.ingest('DEMO',key,title,key+'.txt',text.encode(),kind='demo')
            with self.db() as c: state=c.execute('SELECT state FROM docs WHERE id=?',(did,)).fetchone()[0]
            if state=='pending': self.approve(did,'bundled synthetic fixture')
    def documents(self,scope):
        with self.db() as c: return [dict(r) for r in c.execute('SELECT * FROM docs WHERE scope=? ORDER BY source,version',(scope,))]
    def active(self,scope):
        with self.db() as c:
            rows=[dict(r) for r in c.execute("SELECT chunks.*,docs.scope,docs.source,docs.title,docs.version,docs.sha,docs.kind FROM chunks JOIN docs ON docs.id=chunks.doc_id WHERE docs.scope=? AND docs.state='approved' AND chunks.blocked=0 ORDER BY chunks.id",(scope,))]
        if len(rows)>MAX_CHUNKS: raise ValueError('Scope exceeds 500 approved searchable chunks; split into smaller scopes')
        return rows
    def log_answer(self,result):
        # Deliberately stores metadata only; explicit export is separate.
        with self.db() as c: self.event(c,'answer',{'question_sha':digest(result['question']),'scope':result['scope'],'provider':result['provider'],'model':result['model'],'status':result['status'],'sources':[r['id'] for r in result['hits']], 'policy':VERSION,'seconds':result['seconds']})
    def review_answer(self,result,reviewer,decision,rationale):
        if result['status']!='DRAFT_FOR_REVIEW' or decision not in ('accept_for_lab','reject') or not reviewer.strip() or not rationale.strip(): raise ValueError('Draft, reviewer, decision and rationale required')
        if SECRET.search(reviewer) or SECRET.search(rationale): raise ValueError('Credential-like review content blocked')
        base={k:v for k,v in result.items() if k!='review'}
        with self.db() as c:
            # A review of a superseded or retired source is not permitted.
            active={r['id'] for r in self.active(result['scope'])}
            if not {x['chunk_id'] for x in result['claims']}<=active: raise ValueError('Source changed; rerun before review')
            result['review']={'reviewer':reviewer,'decision':decision,'rationale':rationale,'time':now(),'answer_sha':digest(json.dumps(base,sort_keys=True,ensure_ascii=False))}
            self.event(c,'review',{'answer_sha':result['review']['answer_sha'],'reviewer':reviewer,'decision':decision,'rationale_sha':digest(rationale)})
    def history(self):
        with self.db() as c: return [dict(r) for r in c.execute('SELECT * FROM events ORDER BY id DESC LIMIT 200')]

class Claim(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    text: str
    chunk_id: str
    quote: str
class Answer(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    status: Literal['answer','insufficient']
    claims: list[Claim]

NUM=re.compile(r'(?<![\w])[-+]?\d[\d,]*(?:\.\d+)?%?')
def validate(answer: Answer,hits):
    if answer.status=='insufficient':
        if answer.claims: raise ValueError('Abstention must not contain claims')
        return
    if not 1<=len(answer.claims)<=5: raise ValueError('Expected 1–5 claims')
    lookup={r['id']:r for r in hits}
    for claim in answer.claims:
        q=norm(claim.quote); t=norm(claim.text)
        if claim.chunk_id not in lookup or len(q)<12 or q not in lookup[claim.chunk_id]['text']: raise ValueError('Invalid citation or quote')
        if not t or len(t)>1000 or SECRET.search(t) or INJECTION.search(t) or INJECTION.search(q): raise ValueError('Unsafe or empty claim')
        if not set(NUM.findall(t))<=set(NUM.findall(q)): raise ValueError('Unsupported numeric token in claim')
        # Numeric token match is not semantic entailment; human review required.
