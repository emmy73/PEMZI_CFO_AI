"""Single authenticated gateway. Local synthetic/de-identified pilot, not production."""
import hashlib,hmac,json,os,re,uuid
from pemzi_security.core import Gateway,Denied,IntegrityError,canonical,digest,audit_denial
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pemzi_memory.core import validate_value
from pemzi_rag.core import SECRET,INJECTION,chunk_text
from pemzi_rag.engine import ask
from .finance import parse_csv,analyze

class ReadOnlyCorpus:
    def __init__(self,rows): self.rows=rows
    def active(self,scope): return self.rows if scope=='APPROVED' else []
    def log_answer(self,result): pass # gateway records metadata, no plaintext questions

class Commercial(Gateway):
    def __init__(self,root,key,**kwargs):
        super().__init__(root,key,**kwargs)
        with self.db() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS assets(id TEXT PRIMARY KEY,tenant TEXT NOT NULL,project TEXT NOT NULL,owner TEXT NOT NULL,kind TEXT NOT NULL,status TEXT NOT NULL,fp TEXT NOT NULL,nonce BLOB NOT NULL,payload BLOB NOT NULL,UNIQUE(tenant,project,kind,fp));''')
    @staticmethod
    def aad(r): return canonical(['PEMZI13-asset-v1',*[r[k] for k in ('id','tenant','project','owner','kind','status','fp')]])
    def seal(self,r,data):
        n=os.urandom(12); return n,AESGCM(self.enc).encrypt(n,canonical(data),self.aad(r))
    def opened(self,r):
        try:
            data=json.loads(AESGCM(self.enc).decrypt(r['nonce'],r['payload'],self.aad(r)))
            if r['fp']!=digest(data['source']): raise ValueError('Source fingerprint mismatch')
            return data
        except Exception as e: raise IntegrityError('Asset integrity failure') from e
    def find_asset(self,db,u,aid):
        r=db.execute('SELECT * FROM assets WHERE id=? AND tenant=? AND project=?',(aid,u['tenant'],u['project'])).fetchone()
        if not r or (u['role']=='analyst' and r['owner']!=u['username']): raise Denied('Asset unavailable')
        return dict(r)
    def _pub(self,r): return {k:r[k] for k in ('id','tenant','project','owner','kind','status','fp')}|{'data':self.opened(r)}
    def _insert(self,db,u,kind,data):
        if db.execute('SELECT COUNT(*) FROM assets WHERE tenant=? AND project=?',(u['tenant'],u['project'])).fetchone()[0]>=300: raise Denied('Scope record limit')
        r=dict(id=uuid.uuid4().hex,tenant=u['tenant'],project=u['project'],owner=u['username'],kind=kind,status='PENDING',fp=digest(data['source']))
        n,b=self.seal(r,data)
        try: db.execute('INSERT INTO assets VALUES(?,?,?,?,?,?,?,?,?)',tuple(r[k] for k in ('id','tenant','project','owner','kind','status','fp'))+(n,b))
        except Exception as e:
            import sqlite3
            if isinstance(e,sqlite3.IntegrityError): raise Denied('Duplicate submission') from e
            raise
        self._event(db,'ASSET_SUBMIT',u['username'],u['tenant'],u['project'],r['id'],kind); return r['id']
    @audit_denial
    def submit_accounts(self,token,text):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); u=self._auth(db,token,('analyst',)); self._check_halt(db,u)
            rows=parse_csv(text); result=analyze(rows)
            return self._insert(db,u,'accounts',{'source':rows,'analysis':result,'input_sha256':hashlib.sha256(text.encode()).hexdigest(),'preferences':self._preferences(db,u,u['username'])})
    @audit_denial
    def preview_document(self,token,raw,ext,unit):
        from .documents import parse_isolated,issue,UNITS,DocumentError
        if unit not in UNITS: raise DocumentError('Select source units.')
        with self.db() as db:
            u=self._auth(db,token,('analyst',)); self._check_halt(db,u)
        doc=parse_isolated(raw,ext)
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); u=self._auth(db,token,('analyst',)); self._check_halt(db,u)
            result=issue(self,token,doc,unit)
            self._event(db,'DOCUMENT_PREVIEW',u['username'],u['tenant'],u['project'],status=doc['format']+':'+doc['source_sha256'])
            return result
    @audit_denial
    def preview_documents(self,token,files,unit):
        from .documents import combine_documents,issue
        with self.db() as db:
            u=self._auth(db,token,('analyst',)); self._check_halt(db,u)
        doc=combine_documents(files,unit)
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE');u=self._auth(db,token,('analyst',));self._check_halt(db,u)
            result=issue(self,token,doc,unit)
            self._event(db,'DOCUMENT_PREVIEW',u['username'],u['tenant'],u['project'],status=doc['format']+':'+doc['source_sha256'])
            return result
    @audit_denial
    def submit_document_accounts(self,token,proof,text,refs,note):
        from .documents import reconcile
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); u=self._auth(db,token,('analyst',)); self._check_halt(db,u)
            rows,provenance=reconcile(self,token,proof,text,refs,note); result=analyze(rows)
            return self._insert(db,u,'accounts',{'source':rows,'analysis':result,'input_sha256':hashlib.sha256(text.encode()).hexdigest(),'preferences':self._preferences(db,u,u['username']),'document_provenance':provenance})
    @audit_denial
    def preview_statements(self,token,files,unit):
        from .statements import prepare,seal
        with self.db() as db:
            u=self._auth(db,token,('analyst',)); self._check_halt(db,u)
        payload=prepare(files,unit)
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE');u=self._auth(db,token,('analyst',));self._check_halt(db,u)
            self._event(db,'STATEMENT_PREVIEW',u['username'],u['tenant'],u['project'],status=hashlib.sha256(canonical(payload['sources'])).hexdigest())
            return seal(self,token,payload)
    @audit_denial
    def review_statements(self,token,proof,text,note):
        from .statements import open_proof,map_records,canonical_records,evaluate as evaluate_fi
        with self.db() as db:
            u=self._auth(db,token,('analyst',));self._check_halt(db,u)
        p=open_proof(self,token,proof)
        return p,evaluate_fi(p,canonical_records(map_records(p,text,note)))
    @audit_denial
    def submit_statements(self,token,proof,text,note):
        from .statements import open_proof,map_records,canonical_records,evaluate as evaluate_fi,DocumentError
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE');u=self._auth(db,token,('analyst',));self._check_halt(db,u)
            p=open_proof(self,token,proof);mapped=map_records(p,text,note);source=canonical_records(mapped);analysis=evaluate_fi(p,source)
            failed=[c for c in analysis['checks'] if c['status']=='FAIL']
            if failed:raise DocumentError('Reconciliation failed: '+ '; '.join(x['end']+' '+x['check']+' (gap '+x['gap']+' NGN m)' for x in failed[:5])+'. Correct mapping or source before submission.')
            pr={'sources':p['sources'],'evidence':p['evidence'],'unit':p['unit'],'warnings':p['warnings'],'mapping_csv':text,'mapped':mapped,'note':note.strip(),'proposal':p['proposal']}
            return self._insert(db,u,'statements',{'source':source,'analysis':analysis,'statement_provenance':pr,'input_sha256':hashlib.sha256(canonical(source)).hexdigest(),'preferences':self._preferences(db,u,u['username'])})
    @audit_denial
    def submit_policy(self,token,title,text):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); u=self._auth(db,token,('analyst',)); self._check_halt(db,u)
            if not isinstance(title,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 ._-]{0,79}',title) or not isinstance(text,str) or not 20<=len(text)<=12000 or SECRET.search(title+' '+text) or INJECTION.search(text): raise ValueError('Invalid policy or blocked pattern')
            # Unique title per active policy; new submission supersedes only on review.
            return self._insert(db,u,'policy',{'source':{'title':title,'text':text}})
    @audit_denial
    def submit_preference(self,token,key,value):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); u=self._auth(db,token,('analyst',)); self._check_halt(db,u)
            if key not in ('report_audience','response_style'): raise ValueError('Unsupported pilot preference')
            validate_value(key,value)
            # Owner is part of source fingerprint so independent users can share values.
            return self._insert(db,u,'preference',{'source':{'key':key,'value':value,'owner':u['username'],'proposal':uuid.uuid4().hex,'expires':self.clock()+30*86400}})
    @audit_denial
    def list_assets(self,token):
        with self.db() as db:
            u=self._auth(db,token); rows=db.execute('SELECT * FROM assets WHERE tenant=? AND project=? ORDER BY rowid DESC',(u['tenant'],u['project']))
            return [{k:r[k] for k in ('id','kind','status','owner','fp')} for r in rows if u['role']!='analyst' or r['owner']==u['username']]
    @audit_denial
    def get_asset(self,token,aid):
        with self.db() as db: return self._pub(self.find_asset(db,self._auth(db,token),aid))
    def _change(self,db,r,data,status):
        r=dict(r,status=status); n,b=self.seal(r,data); db.execute('UPDATE assets SET status=?,nonce=?,payload=? WHERE id=?',(status,n,b,r['id']))
    @audit_denial
    def decide_asset(self,token,aid,fp,approve):
        if type(approve) is not bool: raise Denied('Explicit decision required')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); u=self._auth(db,token,('reviewer',)); r=self.find_asset(db,u,aid); d=self.opened(r)
            if r['owner']==u['username'] or r['status']!='PENDING' or type(fp) is not str or not hmac.compare_digest(r['fp'],fp): raise Denied('Not the exact pending request')
            if approve:
                self._check_halt(db,u)
                if r['kind']=='accounts':
                    if analyze(d['source'])!=d['analysis']: raise IntegrityError('Financial reconciliation changed')
                elif r['kind']=='statements':
                    from .statements import validate_snapshot
                    validate_snapshot(d)
                else:
                    # First approved competing version wins; all other pending versions are superseded.
                    src=d['source']; key='title' if r['kind']=='policy' else 'key'
                    if r['kind']=='preference' and src['expires']<=self.clock(): raise Denied('Preference expired')
                    for other in db.execute('SELECT * FROM assets WHERE tenant=? AND project=? AND kind=? AND id<>? AND status IN (\'ACTIVE\',\'PENDING\')',(u['tenant'],u['project'],r['kind'],aid)).fetchall():
                        od=self.opened(other); osrc=od['source']
                        if osrc[key].casefold()!=src[key].casefold() or (r['kind']=='preference' and other['owner']!=r['owner']): continue
                        # Retire all competing active/pending versions atomically; no stale approval.
                        self._change(db,other,od,'SUPERSEDED'); self._event(db,'ASSET_SUPERSEDE',u['username'],u['tenant'],u['project'],other['id'])
            d['review']={'by':u['username'],'at':self.clock(),'decision':'approve' if approve else 'reject'}
            status=('APPROVED' if r['kind'] in ('accounts','statements') else 'ACTIVE') if approve else 'REJECTED'
            self._change(db,r,d,status); self._event(db,'ASSET_DECIDE',u['username'],u['tenant'],u['project'],aid,status); return status
    def _preferences(self,db,u,owner):
        out={}
        for r in db.execute("SELECT * FROM assets WHERE tenant=? AND project=? AND owner=? AND kind='preference' AND status='ACTIVE'",(u['tenant'],u['project'],owner)):
            s=self.opened(r)['source']
            if s['expires']>self.clock(): out[s['key']]=s['value']
        return out
    @audit_denial
    def forget_preferences(self,token):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); u=self._auth(db,token,('analyst',)); count=db.execute("DELETE FROM assets WHERE tenant=? AND project=? AND owner=? AND kind='preference'",(u['tenant'],u['project'],u['username'])).rowcount
            self._event(db,'PREFERENCE_FORGET',u['username'],u['tenant'],u['project'],status=str(count)); return count
    @audit_denial
    def retire_policy(self,token,aid):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); u=self._auth(db,token,('reviewer',)); r=self.find_asset(db,u,aid)
            if r['kind']!='policy' or r['status']!='ACTIVE': raise Denied('Active policy required')
            self._change(db,r,self.opened(r),'RETIRED'); self._event(db,'POLICY_RETIRE',u['username'],u['tenant'],u['project'],aid)
    @audit_denial
    def search_policy(self,token,question):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); u=self._auth(db,token)
            if not isinstance(question,str) or not 1<=len(question)<=500 or SECRET.search(question) or INJECTION.search(question): raise ValueError('Question blocked')
            rows=[]
            for r in db.execute("SELECT * FROM assets WHERE tenant=? AND project=? AND kind='policy' AND status='ACTIVE'",(u['tenant'],u['project'])):
                s=self.opened(r)['source']
                for i,ch in enumerate(chunk_text(s['text']),1):
                    rows.append({'id':f"{r['id']}-{i}",'doc_id':r['id'],'scope':'APPROVED','source':r['id'],'title':s['title'],'version':1,'sha':r['fp'],'kind':'private','locator':f'chunk {i}','text':ch,'blocked':0})
            if len(rows)>500: raise Denied('Corpus exceeds 500 chunks')
            result=ask(ReadOnlyCorpus(rows),'APPROVED',question,provider='extractive',cloud_allowed=False)
            self._event(db,'POLICY_SEARCH',u['username'],u['tenant'],u['project'],status=result['status'])
            return {'status':result['status'],'claims':result['claims'],'sources':[{k:r[k] for k in ('id','title','sha','locator')} for r in result['hits']],'warning':'Extractive result; verify relevance, completeness and applicability.'}
    @audit_denial
    def export(self,token,aid,fmt):
        from .reports import render
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); u=self._auth(db,token); r=self.find_asset(db,u,aid); d=self.opened(r)
            if r['kind'] not in ('accounts','statements') or r['status']!='APPROVED' or fmt not in ('xlsx','docx','pdf','json'): raise Denied('Approved financial snapshot required')
            if r['kind']=='statements':
                from .statement_reports import render_statement
                from .statements import validate_snapshot
                validate_snapshot(d);raw,mime=render_statement(self._pub(r),fmt)
            else:raw,mime=render(self._pub(r),fmt)
            self._event(db,'REPORT_EXPORT',u['username'],u['tenant'],u['project'],aid,fmt+':'+hashlib.sha256(raw).hexdigest()); return raw,mime
