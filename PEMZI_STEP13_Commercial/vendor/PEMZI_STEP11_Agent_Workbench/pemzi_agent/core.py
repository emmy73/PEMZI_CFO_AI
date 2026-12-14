"""Bounded agent loop. Local, synthetic, single-user. No external actions."""
from contextlib import contextmanager
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,math,sqlite3,uuid
from .adapters import tool_engine,memory_preview
from .planner import choose

POLICY='agent-policy-v1'
GOALS=('performance_review','board_report')
PERIODS=('2026-10','2026-11','2026-12')
TERMINAL={'COMPLETED','DENIED','ERROR','REJECTED','STOPPED','NEEDS_RECONCILIATION'}

def canonical(x): return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)
def fingerprint(x): return hashlib.sha256(canonical(x).encode()).hexdigest()
def now(): return datetime.now(timezone.utc).isoformat()

def check_role(role,expected):
    if role!=expected: raise PermissionError('Role not permitted')

def allowed_actions(r):
    if r['status']!='READY': return []
    d=r['data']
    if 'memory' not in d: return ['recall']
    if 'accounts' not in d: return ['accounts']
    missing=[k for k in ('revenue_variance','expense_variance') if k not in d]
    if missing: return missing
    if 'policy' not in d: return ['policy']
    if 'verified' not in d: return ['verify']
    if r['goal']=='board_report' and 'report' not in d: return ['request_report']
    return ['finalize']

def topic_for(d):
    if d['revenue_variance']['result']['favorable_variance']<0: return 'cash_forecast'
    if d['expense_variance']['result']['favorable_variance']<0: return 'payment_approval'
    return None

def verify(d,period):
    a=d['accounts']['result']
    if a['period']!=period or a['unit']!='NGN million': raise ValueError('Accounts provenance mismatch')
    for kind,actual,budget in [('revenue',a['revenue'],a['budget_revenue']),('expense',a['expense'],a['budget_expense'])]:
        v=d[kind+'_variance']['result']; diff=actual-budget; favor=diff if kind=='revenue' else -diff
        expected='favorable' if favor>0 else 'unfavorable' if favor<0 else 'on_budget'
        if not math.isclose(v['actual_minus_budget'],diff,abs_tol=1e-9) or not math.isclose(v['favorable_variance'],favor,abs_tol=1e-9) or v['classification']!=expected: raise ValueError('Variance reconciliation failed')
        if budget and not math.isclose(v['variance_pct'],diff/budget,abs_tol=1e-9): raise ValueError('Percentage reconciliation failed')
        if not budget and v['variance_pct'] is not None: raise ValueError('Undefined ratio must be null')
    topic=topic_for(d); p=d['policy']
    if p['topic']!=topic: raise ValueError('Policy routing mismatch')
    if topic:
        result=p['result']; ids={s['id'] for s in result['sources']}
        marker={'cash_forecast':'every Monday','payment_approval':'two authorized approvers'}[topic]
        if result['status']!='DRAFT_FOR_REVIEW' or not result['claims'] or not all(c['chunk_id'] in ids and c['quote'] for c in result['claims']) or not any(marker.casefold() in c['quote'].casefold() for c in result['claims']): raise ValueError('Expected policy evidence missing')
    elif p['result'] is not None: raise ValueError('Unexpected policy')
    profit=a['revenue']-a['expense']
    return {'operating_profit':profit,'operating_margin':profit/a['revenue'] if a['revenue'] else None,'unit':'NGN million; margin decimal','budget_operating_profit':a['budget_revenue']-a['budget_expense'],'profit_variance':profit-(a['budget_revenue']-a['budget_expense']),'review_required':True,'limitations':['Synthetic accounts only','No balance sheet or cash-flow amounts; liquidity cannot be concluded','Policy relevance and financial interpretation require human review']}

class Agent:
    def __init__(self,root):
        self.root=Path(root).resolve(); self.root.mkdir(parents=True,exist_ok=True); self.path=self.root/'agent.sqlite3'
        with self.db() as db:
            db.executescript('CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, ts TEXT, state TEXT); CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, ts TEXT, run_id TEXT, action TEXT, status TEXT, detail TEXT);')
    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=20); db.row_factory=sqlite3.Row
        try:
            with db: yield db
        finally: db.close()
    def _get(self,db,rid):
        row=db.execute('SELECT state FROM runs WHERE id=?',(rid,)).fetchone()
        if row is None: raise KeyError('Unknown run')
        return json.loads(row['state'])
    def get(self,rid):
        with self.db() as db: return self._get(db,rid)
    def history(self):
        with self.db() as db: return [json.loads(x['state']) for x in db.execute('SELECT state FROM runs ORDER BY ts DESC LIMIT 100')]
    def events(self,rid):
        with self.db() as db: return [dict(x) for x in db.execute('SELECT * FROM events WHERE run_id=? ORDER BY seq',(rid,))]
    def _save(self,db,r,action,detail=''):
        db.execute('UPDATE runs SET state=? WHERE id=?',(canonical(r),r['id'])); db.execute('INSERT INTO events(ts,run_id,action,status,detail) VALUES(?,?,?,?,?)',(now(),r['id'],action,r['status'],detail))
    def create(self,goal,period,max_steps=9,role='analyst'):
        check_role(role,'analyst')
        if goal not in GOALS or period not in PERIODS or type(max_steps) is not int or not 1<=max_steps<=12: raise ValueError('Invalid synthetic run specification')
        rid=uuid.uuid4().hex; r={'id':rid,'policy':POLICY,'goal':goal,'period':period,'max_steps':max_steps,'used':0,'status':'READY','data':{},'pending':None,'inflight':None,'reason':'Created'}; r['spec_hash']=fingerprint([POLICY,goal,period,max_steps])
        with self.db() as db:
            db.execute('INSERT INTO runs VALUES(?,?,?)',(rid,now(),canonical(r))); self._save(db,r,'CREATE')
        return r
    def _spec(self,r):
        if r['spec_hash']!=fingerprint([POLICY,r['goal'],r['period'],r['max_steps']]) or r['policy']!=POLICY: raise ValueError('Run specification mismatch')
    def _engine(self,r): return tool_engine(self.root/'runs'/r['id']/'tools')
    def _call(self,r,name,args):
        e=self._engine(r); c=e.submit(name,args,actor='analyst',origin='manual',expected=(name,args))
        expected='PENDING_APPROVAL' if name=='generate_report' else 'EXECUTED'
        if c['status']!=expected: raise RuntimeError('Tool did not reach expected status')
        return {'id':c['id'],'fingerprint':c['fingerprint'],'status':c['status'],'result':c['result']}
    def _perform(self,r,action):
        d=r['data']; p=r['period']
        if action=='recall':
            bundle=memory_preview(); return {'memory':{'approved_count':len(bundle['memory']),'notes_count':len(bundle['session_notes']),'authority':bundle['authority'],'fixture_only':True}}
        if action=='accounts': return {'accounts':self._call(r,'query_management_accounts',{'period':p})}
        if action in ('revenue_variance','expense_variance'):
            kind=action.split('_')[0]; a=d['accounts']['result']; return {action:self._call(r,'budget_variance',{'kind':kind,'actual':a[kind],'budget':a['budget_'+kind]})}
        if action=='policy':
            topic=topic_for(d); return {'policy':{'topic':topic,**(self._call(r,'retrieve_policy',{'topic':topic}) if topic else {'status':'SKIPPED','result':None})}}
        if action=='verify': return {'verified':verify(d,p)}
        if action=='request_report': return {'request':self._call(r,'generate_report',{'period':p})}
        if action=='finalize':
            v=verify(d,p)
            if r['goal']=='board_report': self._check_report(r,d['report'])
            return {'final':dict(v,status='DRAFT_FOR_REVIEW',report_generated=r['goal']=='board_report')}
        raise PermissionError('Action not permitted')
    def _check_report(self,r,record):
        c=self._engine(r).get(record['id']); out=c['result']
        if c['tool']!='generate_report' or c['args']!={'period':r['period']} or c['status']!='EXECUTED' or c['reviewer']!='reviewer' or c['fingerprint']!=record['fingerprint'] or out!=record['result']: raise ValueError('Approved report record mismatch')
        name='reports/'+c['id']+'.md'
        if out['report']!=name: raise ValueError('Report path mismatch')
        path=self._engine(r).root/name
        if path.is_symlink() or path.resolve().parent!=self._engine(r).root/'reports' or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=out['sha256']: raise ValueError('Report integrity check failed')
    def advance(self,rid,planner='rules',cloud_allowed=False,role='analyst'):
        check_role(role,'analyst')
        if planner not in ('rules','openai','faulty') or type(cloud_allowed) is not bool: raise ValueError('Invalid planner configuration')
        # Claim before any planner call; a second worker cannot execute concurrently.
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); r=self._get(db,rid); self._spec(r)
            if r['status']!='READY': return r
            allowed=allowed_actions(r)
            reserve=3 if allowed==['request_report'] else 1
            if r['used']+reserve>r['max_steps']:
                r.update(status='STOPPED',reason='Step budget exhausted or insufficient for report approval and finalization'); self._save(db,r,'BUDGET_STOP'); return r
            token=uuid.uuid4().hex; r.update(status='EXECUTING',inflight=token,used=r['used']+1,reason='Claimed next action'); self._save(db,r,'CLAIM',f'planner={planner}; allowed={",".join(allowed)}; actor=analyst; cloud_consent={cloud_allowed}')
        action='planner'; result=None; status='READY'; reason='Step completed'
        try:
            action=choose(allowed,planner,cloud_allowed)
            if action not in allowed: status='DENIED'; reason='Planner proposed non-permitted action'; action='invalid_proposal'
            else:
                result=self._perform(r,action)
                if action=='request_report': status='WAITING_APPROVAL'
                if action=='finalize': status='COMPLETED'
        except Exception as e:
            status='NEEDS_RECONCILIATION' if action=='request_report' else 'ERROR'; reason='Step failed ('+type(e).__name__+')'
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); latest=self._get(db,rid)
            if latest['status']!='EXECUTING' or latest['inflight']!=token: raise RuntimeError('Execution checkpoint mismatch; reconcile')
            if result:
                if action=='request_report': latest['pending']=result['request']
                else: latest['data'].update(result)
            latest.update(status=status,reason=reason,inflight=None); self._save(db,latest,action,reason); return latest
    def run(self,rid,planner='rules',cloud_allowed=False,role='analyst'):
        check_role(role,'analyst')
        for _ in range(13):
            r=self.advance(rid,planner,cloud_allowed,role)
            if r['status']!='READY': return r
        raise RuntimeError('Unexpected loop bound')
    def decide(self,rid,approve,role='reviewer'):
        check_role(role,'reviewer')
        if type(approve) is not bool: raise ValueError('Boolean decision required')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); r=self._get(db,rid); self._spec(r)
            if r['status']!='WAITING_APPROVAL': raise ValueError('Run not waiting for approval')
            if r['used']>=r['max_steps']: raise ValueError('No approval budget')
            token=uuid.uuid4().hex; r.update(status='EXECUTING',inflight=token,used=r['used']+1,reason='Reviewer decision in progress'); self._save(db,r,'REVIEW_CLAIM')
        status='NEEDS_RECONCILIATION'; reason='Decision failed; inspect underlying tool ledger'; record=None
        try:
            e=self._engine(r); pending=r['pending']; c=e.get(pending['id'])
            if c['tool']!='generate_report' or c['args']!={'period':r['period']} or c['fingerprint']!=pending['fingerprint'] or c['status']!='PENDING_APPROVAL': raise ValueError('Pending request mismatch')
            c=e.decide(c['id'],'reviewer',approve)
            if approve:
                record={k:c[k] for k in ('id','fingerprint','status','result')}; self._check_report(r,record); status='READY'; reason='Report approved and integrity checked'
            elif c['status']=='REJECTED': status='REJECTED'; reason='Reviewer declined report'
        except Exception: pass
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); latest=self._get(db,rid)
            if latest['inflight']!=token or latest['status']!='EXECUTING': raise RuntimeError('Decision checkpoint mismatch')
            if status=='READY': latest['data']['report']=record
            if status in ('READY','REJECTED'): latest['pending']=None
            latest.update(status=status,reason=reason,inflight=None); self._save(db,latest,'APPROVE' if approve else 'REJECT',reason); return latest
    def reconcile(self,rid,confirmation,role='reviewer'):
        """Never retries an uncertain action; operator confirms all workers have stopped."""
        check_role(role,'reviewer')
        if confirmation!='WORKERS_STOPPED': raise ValueError('Explicit confirmation required')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE'); r=self._get(db,rid)
            if r['status']!='EXECUTING': raise ValueError('Only interrupted execution can be quarantined')
            r.update(status='NEEDS_RECONCILIATION',inflight=None,reason='Interrupted run quarantined; inspect tool ledger and files; no retry'); self._save(db,r,'QUARANTINE'); return r
    def presentation(self,rid):
        """Transient approved demo context; never include it in durable evidence exports."""
        r=self.get(rid)
        if r['status']!='COMPLETED': raise ValueError('Completed run required')
        mem={x['key']:x['value'] for x in memory_preview()['memory']}
        v=r['data']['final']
        return {'audience':mem.get('report_audience','analyst'),'display_scale':mem.get('display_scale','millions'),
                'operating_profit_display':f"NGN {v['operating_profit']:,.2f} million",
                'operating_margin_display':f"{v['operating_margin']:.2%}" if v['operating_margin'] is not None else 'Unavailable',
                'status':'DRAFT_FOR_REVIEW','synthetic_fixture_only':True}
    def evidence(self,rid):
        r=self.get(rid); path=self.root/'runs'/rid/'tools'/'tools.sqlite3'
        e=self._engine(r) if path.is_file() else None
        return {'run':r,'events':self.events(rid),'tool_calls':e.history() if e else [],'tool_events':e.events() if e else []}
