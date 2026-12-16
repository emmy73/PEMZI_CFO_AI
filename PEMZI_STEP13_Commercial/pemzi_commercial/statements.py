"""Comprehensive statement mapping and deterministic analytics. Missing means unavailable, never zero."""
import base64,calendar,csv,datetime as dt,hashlib,hmac,io,json,os,re,subprocess,sys,threading
from decimal import Decimal as D,InvalidOperation,ROUND_HALF_EVEN,localcontext
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from .documents import DocumentError,FORMATS,MAX_FILE,MAX_FILES,MAX_BATCH,UNITS,parse_isolated
from .statement_static import numeric,MAX_STATIC_BYTES
from pemzi_security.core import Denied
FORMATS_FI=tuple(sorted(set(FORMATS)|{'.xlsm'}))
MAX_PROOF=850000;MAX_REVIEW_BODY=1200000;MAX_MAPPING=100000; MAX_EVIDENCE=500000
SLOTS=threading.BoundedSemaphore(1)
COLS=('statement','start','end','metric','ref','sign')
Q=D('0.000001'); TOL=D('0.000002')
METRICS={
 'PL':{'revenue':'Revenue','cogs':'Cost of goods sold','gross_profit':'Gross profit','opex':'Reported operating/ordinary expenses','ordinary_result':'Reported ordinary income','operating_profit':'Operating profit / EBIT (explicit)','other_net':'Net other income','net_income':'Reported net income','interest':'Interest expense','tax':'Income tax expense','depreciation_amortization':'Depreciation and amortization','budget_revenue':'Budget revenue','budget_cogs':'Budget COGS','budget_opex':'Budget operating expenses','budget_net_income':'Budget net income','budget_operating_profit':'Budget operating profit'},
 'SFP':{'assets':'Total assets','liabilities':'Total liabilities','equity':'Total equity','liabilities_equity':'Reported total liabilities and equity','current_assets':'Current assets','current_liabilities':'Current liabilities','cash':'Cash and equivalents (confirmed)','inventory':'Inventory','receivables':'Trade receivables (confirmed)','payables':'Trade payables (confirmed)','debt':'Interest-bearing debt (confirmed)'},
 'CF':{'cfo':'Operating cash flow','cfi':'Investing cash flow','cff':'Financing cash flow','fx':'FX effect on cash','net_change':'Net change in cash','opening_cash':'Opening cash','closing_cash':'Closing cash','capex':'Capital expenditure (positive outflow)'}}
ALIASES={
 'PL':{'total income':'revenue','revenue':'revenue','total revenue':'revenue','net sales':'revenue','total cogs':'cogs','cost of goods sold':'cogs','cost of sales':'cogs','gross profit':'gross_profit','total expense':'opex','operating expenses':'opex','net ordinary income':'ordinary_result','operating profit':'operating_profit','ebit':'operating_profit','net other income':'other_net','net income':'net_income','profit after tax':'net_income','net profit':'net_income','interest expense':'interest','income tax expense':'tax','depreciation and amortization':'depreciation_amortization','depreciation and amortisation':'depreciation_amortization','budget revenue':'budget_revenue','budget cogs':'budget_cogs','budget operating expenses':'budget_opex','budget net income':'budget_net_income','budget operating profit':'budget_operating_profit'},
 'SFP':{'total assets':'assets','total liabilities':'liabilities','total equity':'equity','total liabilities & equity':'liabilities_equity','total liabilities and equity':'liabilities_equity','total current assets':'current_assets','current assets':'current_assets','total current liabilities':'current_liabilities','current liabilities':'current_liabilities','cash and cash equivalents':'cash','inventory':'inventory','total inventory':'inventory','trade receivables':'receivables','trade payables':'payables','interest bearing debt':'debt','interest-bearing debt':'debt'},
 'CF':{'net cash from operating activities':'cfo','net cash provided by operating activities':'cfo','operating cash flow':'cfo','net cash from investing activities':'cfi','investing cash flow':'cfi','net cash from financing activities':'cff','financing cash flow':'cff','effect of exchange rate changes on cash':'fx','net change in cash':'net_change','opening cash':'opening_cash','closing cash':'closing_cash','capital expenditure':'capex'}}

def norm(x):return ' '.join(x.casefold().replace('_',' ').strip().split())
def month_bounds(y,m):return dt.date(y,m,1).isoformat(),dt.date(y,m,calendar.monthrange(y,m)[1]).isoformat()
MONTHS={m.casefold():i for i,m in enumerate(calendar.month_abbr) if i}
def period(value):
    v=value.strip()
    try:
        if re.fullmatch(r'20\d\d-\d\d',v):return month_bounds(*map(int,v.split('-')))
        m=re.fullmatch(r'([A-Za-z]{3})\s+(\d{2}|20\d{2})',v)
        if m and m[1].lower() in MONTHS:return month_bounds(int(m[2])+(2000 if len(m[2])==2 else 0),MONTHS[m[1].lower()])
        m=re.fullmatch(r'([A-Za-z]{3})\s+(\d{1,2}),\s*(\d{2}|20\d{2})',v)
        if m and m[1].lower() in MONTHS:
            date=dt.date(int(m[3])+(2000 if len(m[3])==2 else 0),MONTHS[m[1].lower()],int(m[2])).isoformat();return date,date
        if re.fullmatch(r'20\d\d-\d\d-\d\d',v):date=dt.date.fromisoformat(v).isoformat();return date,date
    except ValueError:pass
    return None

def static_isolated(raw,ext):
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('PEMZI_','OPENAI_','OLLAMA_','PYTHONPATH','PYTHONHOME'))};env['PYTHONNOUSERSITE']='1'
    try:r=subprocess.run([sys.executable,'-m','pemzi_commercial.statement_worker',ext],input=raw,capture_output=True,timeout=35,env=env,cwd=str(Path(__file__).resolve().parents[1]))
    except subprocess.TimeoutExpired as ex:raise DocumentError('Static extraction timed out.') from ex
    if r.returncode or len(r.stdout)>MAX_STATIC_BYTES:raise DocumentError('Static extraction failed or exceeded output limit.')
    try:d=json.loads(r.stdout)
    except ValueError as ex:raise DocumentError('Invalid static extraction response.') from ex
    if 'error' in d:raise DocumentError(d['error'])
    if d.get('source_sha256')!=hashlib.sha256(raw).hexdigest():raise DocumentError('Static extraction fingerprint mismatch.')
    return d

def prepare(files,unit):
    if unit not in UNITS or not isinstance(files,list) or not 1<=len(files)<=MAX_FILES:raise DocumentError('Select 1–5 documents and explicit NGN units.')
    if any(type(raw) is not bytes or not 1<=len(raw)<=MAX_FILE or ext not in FORMATS_FI for raw,ext in files) or sum(len(raw) for raw,ext in files)>MAX_BATCH:raise DocumentError('Unsupported format or upload size.')
    if len({hashlib.sha256(raw).hexdigest() for raw,ext in files})!=len(files):raise DocumentError('Duplicate source file.')
    if not SLOTS.acquire(blocking=False):raise DocumentError('Another statement extraction is in progress.')
    try:
        sources=[];evidence=[];warnings=[]
        for ix,(raw,ext) in enumerate(files,1):
            sid=f'D{ix:02d}'
            try:
                if ext in ('.xlsx','.xlsm'):doc=static_isolated(raw,ext)
                else:
                    d=parse_isolated(raw,ext); doc={**d,'rows':[{'sheet':r['group'],'row':r['locator'],'cells':[[j+1,v,'number' if numeric(v) else 'text'] for j,v in enumerate(r['cells']) if v],'hidden':False} for r in d['evidence']]}
            except DocumentError as exc:raise DocumentError(sid+': '+str(exc)) from exc
            sources.append({'id':sid,**{k:doc[k] for k in ('source_sha256','format','formula_cells','cached_numeric','ignored_parts') if k in doc}})
            warnings.extend(sid+': '+w for w in doc['warnings'])
            hierarchy={}
            for row in doc['rows']:
                # Infer visual hierarchy from left-aligned label columns only. A subtotal is never a child to be added again.
                stack=hierarchy.setdefault(row['sheet'],{})
                cells=row['cells']; path=[];role='unclassified'
                labels=[c for c in cells if c[2]=='text']; nums=[c for c in cells if c[2] in ('number','cached','unavailable')]
                if len(labels)==1 and not period(labels[0][1]) and (not nums or labels[0][0]<min(c[0] for c in nums)):
                    level,label,_=labels[0]; label=label.strip(); subtotal=norm(label).startswith('total ') or norm(label) in ('gross profit','net income','net ordinary income','net other income')
                    if label and len(label)<=160:
                        for k in list(stack):
                            if k>=level:stack.pop(k)
                        path=[stack[k] for k in sorted(stack)]+[label]
                        role='subtotal' if subtotal else 'detail' if nums else 'heading'
                        if role=='heading':stack[level]=label
                evidence.append({'id':f'E{len(evidence)+1:05d}','source':sid,**row,'account_path':path,'row_role':role})
        if len(evidence)>5000 or len(json.dumps(evidence,ensure_ascii=False,separators=(',',':')).encode())>MAX_EVIDENCE:raise DocumentError('Combined statement evidence exceeds review limit. Split documents.')
        proposal,notes=propose(evidence,unit)
        return {'sources':sources,'evidence':evidence,'warnings':warnings+notes,'proposal':proposal,'unit':unit}
    finally:SLOTS.release()

def normalized(v,unit,sign):
    if not numeric(v):raise DocumentError('Selected cell has no usable numeric value.')
    with localcontext() as ctx:
        ctx.prec=40;return (D(v)*D(sign)/UNITS[unit]).quantize(Q,rounding=ROUND_HALF_EVEN)

def proposal_csv(rows):
    buf=io.StringIO(newline='');w=csv.writer(buf,lineterminator='\n');w.writerow(COLS)
    for row in rows:w.writerow([row[k] for k in COLS])
    return buf.getvalue()

def propose(evidence,unit):
    groups={};cand={};notes=[]
    for row in evidence:groups.setdefault((row['source'],row['sheet']),[]).append(row)
    for rows in groups.values():
        # Explicit normalized long-form statement tables, including CSV/TSV/structured Office tables.
        header=('statement','start','end','metric','amount')
        if any(r['hidden'] for r in rows):notes.append('Hidden worksheet excluded from automatic proposals; manual selection only.');continue
        long_heads=[r for r in rows if tuple(norm(c[1]) for c in r['cells'])==header and [c[0] for c in r['cells']]==list(range(1,6))]
        if len(long_heads)==1:
            after=False
            for row in rows:
                if row is long_heads[0]:after=True;continue
                if not after:continue
                cells={c[0]:(c[1],c[2]) for c in row['cells']}
                if set(cells)!=set(range(1,6)):continue
                st,start,end,met=[cells[i][0] for i in range(1,5)]
                if st not in METRICS or met not in METRICS[st] or cells[5][1] not in ('number','cached'):continue
                try:
                    a,b=dt.date.fromisoformat(start),dt.date.fromisoformat(end)
                    if a.isoformat()!=start or b.isoformat()!=end or not 2000<=a.year<=b.year<=2100 or a>b or (st=='SFP' and a!=b) or (st!='SFP' and (b-a).days>366):continue
                except ValueError:continue
                item=dict(statement=st,start=start,end=end,metric=met,ref=f'{row["id"]}:5',sign='1')
                cand.setdefault((st,start,end,met),[]).append((item,normalized(cells[5][0],unit,1)))
            continue
        labels={norm(c[1]) for r in rows for c in r['cells'] if c[2]=='text'}
        # Classification based on explicit summary labels, not file name alone.
        matches=[]
        if 'total assets' in labels and ('total liabilities' in labels or 'total equity' in labels):matches.append('SFP')
        if ('total income' in labels or 'revenue' in labels or 'total revenue' in labels or 'net sales' in labels) and ('net income' in labels or 'gross profit' in labels or 'net profit' in labels or 'operating profit' in labels or 'profit after tax' in labels):matches.append('PL')
        if any(k in labels for k,v in ALIASES['CF'].items() if v=='cfo'):matches.append('CF')
        if len(matches)!=1:continue
        st=matches[0]; heads=[]
        for row in rows:
            p={c[0]:period(c[1]) for c in row['cells'] if c[2]=='text' and period(c[1])}
            if p:heads.append((row,p))
        if len(heads)!=1:continue
        head,periods=heads[0];passed=False
        for row in rows:
            if row is head:passed=True;continue
            if not passed:continue
            textcells=[c for c in row['cells'] if c[2]=='text' and c[0]<min(periods)]
            if len(textcells)!=1:continue
            met=ALIASES[st].get(norm(textcells[0][1]));
            if not met:continue
            for col,value,kind in row['cells']:
                if col not in periods or kind not in ('number','cached'):continue
                start,end=periods[col]
                if st=='SFP':start=end
                elif start==end:continue # exact dates do not establish flow period
                item=dict(statement=st,start=start,end=end,metric=met,ref=f'{row["id"]}:{col}',sign='1')
                cand.setdefault((st,start,end,met),[]).append((item,normalized(value,unit,1)))
    accepted=[];conflicts=0;duplicates=0
    for k,items in sorted(cand.items()):
        if len({v for _,v in items})>1:conflicts+=1;continue
        if len(items)>1:duplicates+=1
        accepted.append(items[0][0])
    # Overlapping flow ranges are not automatically proposed, even when their metrics differ.
    for st in ('PL','CF'):
        spans=sorted({(r['start'],r['end']) for r in accepted if r['statement']==st})
        if any(a[1]>=b[0] for a,b in zip(spans,spans[1:])):
            accepted=[r for r in accepted if r['statement']!=st];notes.append(st+': overlapping flow periods omitted; choose one consistent period basis manually.')
    if conflicts:notes.append(f'{conflicts} conflicting statement/period/metric candidates omitted; select the correct original evidence manually. No summation or automatic revision selection.')
    if duplicates:notes.append(f'{duplicates} matching repeated candidates represented once; verify source versions and scope.')
    notes.append('Automatic mapping is a proposal using exact labels and explicit date headers. TOTAL-only columns, nested ambiguous labels and missing budgets are not inferred. Select evidence manually where required.')
    return proposal_csv(accepted),notes

def seal(g,session,payload):
    p={**payload,'expires':g.clock()+900}; raw=json.dumps(p,ensure_ascii=False,separators=(',',':')).encode();n=os.urandom(12)
    key=hmac.new(g.mac,b'PEMZI-FI-PREVIEW-v1',hashlib.sha256).digest();aad=hashlib.sha256(session.encode()).digest()
    proof=base64.urlsafe_b64encode(n+AESGCM(key).encrypt(n,raw,aad)).decode()
    if len(proof)>MAX_PROOF:raise DocumentError('Statement preview too large; split documents.')
    return p,proof

def open_proof(g,session,proof):
    try:
        if not isinstance(proof,str) or not 1<=len(proof)<=MAX_PROOF:raise ValueError()
        raw=base64.b64decode(proof,altchars=b'-_',validate=True);key=hmac.new(g.mac,b'PEMZI-FI-PREVIEW-v1',hashlib.sha256).digest();p=json.loads(AESGCM(key).decrypt(raw[:12],raw[12:],hashlib.sha256(session.encode()).digest()))
        if p['expires']<=g.clock():raise ValueError()
        return p
    except Exception as exc:raise Denied('Invalid, expired or cross-session statement preview.') from exc

def map_records(p,text,note):
    if not isinstance(text,str) or len(text)>MAX_MAPPING or not isinstance(note,str) or not 10<=len(note.strip())<=1000:raise DocumentError('Mapping or reconciliation note invalid.')
    lookup={f'{row["id"]}:{col}':(row,value,kind) for row in p['evidence'] for col,value,kind in row['cells']}
    reader=csv.reader(io.StringIO(text),strict=True)
    if tuple(next(reader,[]))!=COLS:raise DocumentError('Use the exact statement mapping header.')
    records=[];used=set();keys=set();intervals={}
    for values in reader:
        if not values or not any(values):continue
        if len(values)!=6 or len(records)>=1500:raise DocumentError('Mapping exceeds record limit or has invalid columns.')
        st,start,end,metric,ref,sign=(v.strip() for v in values)
        if st not in METRICS or metric not in METRICS[st] or sign not in ('1','-1') or ref not in lookup:raise DocumentError('Invalid statement, metric, sign or source cell reference.')
        try:
            a,b=dt.date.fromisoformat(start),dt.date.fromisoformat(end)
            if a.isoformat()!=start or b.isoformat()!=end or not 2000<=a.year<=b.year<=2100 or a>b or (st=='SFP' and a!=b) or (st!='SFP' and (b-a).days>366):raise ValueError()
        except ValueError as exc:raise DocumentError('Use explicit ISO dates: SFP same date, flows no longer than 367 days.') from exc
        k=(st,start,end,metric)
        if k in keys or ref in used:raise DocumentError('Duplicate metric/period or reused source cell. Do not double-count.')
        row,v,kind=lookup[ref]
        if kind not in ('number','cached'):raise DocumentError('Selected evidence is not an available numeric cell.')
        # one explicit subtotal/line per metric; no automatic account aggregation.
        n=normalized(v,p['unit'],sign)
        records.append({'statement':st,'start':start,'end':end,'metric':metric,'amount':format(n,'f'),'ref':ref,'sign':sign,'cached':kind=='cached'})
        keys.add(k);used.add(ref);intervals.setdefault(st,set()).add((start,end))
    if not records:raise DocumentError('Select at least one source metric.')
    for st,spans in intervals.items():
        if st=='SFP':continue
        ordered=sorted(spans)
        if any(a[1]>=b[0] for a,b in zip(ordered,ordered[1:])):raise DocumentError('Overlapping flow windows. Choose monthly OR cumulative periods, never both.')
    return sorted(records,key=lambda r:(r['statement'],r['start'],r['end'],r['metric']))

def analyze(records):
    """Pure analysis. No inferred budget, annualization, or unsupported balance substitute."""
    groups={}; findings=[]; checks=[]; outputs=[]; metrics=[]
    for r in records:groups.setdefault((r['statement'],r['start'],r['end']),{})[r['metric']]=D(r['amount'])
    def show(v):
        with localcontext() as ctx:
            ctx.prec=50;return None if v is None else format(v.quantize(Q,rounding=ROUND_HALF_EVEN),'f')
    def ratio(a,b):return None if a is None or b is None or b<=0 else a/b
    def nonnegative(a):return a if a is not None and a>=0 else None
    def plus(*args):return None if any(x is None for x in args) else sum(args,D(0))
    def sub(a,b):return None if a is None or b is None else a-b
    def avg(a,b):return None if a is None or b is None else (a+b)/2
    def balance(date):return groups.get(('SFP',date,date),{})
    def metric(st,start,end,name,v,unit='x',basis=''):
        metrics.append({'statement':st,'start':start,'end':end,'metric':name,'value':show(v),'unit':unit,'basis':basis})
    def check(st,start,end,name,reported,expected):
        gap=sub(reported,expected);status='NOT_TESTABLE' if gap is None else 'PASS' if abs(gap)<=TOL else 'FAIL'
        checks.append({'statement':st,'start':start,'end':end,'check':name,'reported':show(reported),'expected':show(expected),'gap':show(gap),'status':status})
    for (st,start,end),vals in sorted(groups.items()):
        v=vals.get; outputs.append({'statement':st,'start':start,'end':end,'values':{k:show(x) for k,x in sorted(vals.items())}})
        if any(v<0 for k,v in vals.items() if k in ('assets','current_assets','liabilities','current_liabilities','debt','inventory','cogs','opex','interest','tax','depreciation_amortization','capex','budget_cogs','budget_opex')):findings.append(f'{st} {end}: negative reported positive-basis amounts; verify sign, classification and netting. No sign automatically changed.')
        def m(name,value,unit='x',basis=''):metric(st,start,end,name,value,unit,basis)
        def c(name,reported,expected):check(st,start,end,name,reported,expected)
        if st=='SFP':
            c('Accounting equation',v('assets'),plus(v('liabilities'),v('equity')))
            if v('liabilities_equity') is not None:
                c('Assets vs reported liabilities and equity',v('assets'),v('liabilities_equity'));c('Reported liabilities/equity subtotal',v('liabilities_equity'),plus(v('liabilities'),v('equity')))
            c('Current assets within total assets',v('current_assets'),(min(v('current_assets'),v('assets')) if v('assets') is not None and v('current_assets') is not None and min(v('current_assets'),v('assets'))>=0 else None))
            c('Current liabilities within total liabilities',v('current_liabilities'),(min(v('current_liabilities'),v('liabilities')) if v('liabilities') is not None and v('current_liabilities') is not None and min(v('current_liabilities'),v('liabilities'))>=0 else None))
            m('Working capital',sub(v('current_assets'),v('current_liabilities')),'NGN m');m('Current ratio',ratio(nonnegative(v('current_assets')),v('current_liabilities')));m('Quick ratio (CA less inventory)',ratio(nonnegative(sub(nonnegative(v('current_assets')),nonnegative(v('inventory')))),v('current_liabilities')));m('Cash ratio',ratio(nonnegative(v('cash')),v('current_liabilities')))
            m('Liabilities / assets',ratio(nonnegative(v('liabilities')),v('assets')));m('Liabilities / equity',ratio(nonnegative(v('liabilities')),v('equity')));m('Interest-bearing debt / equity',ratio(nonnegative(v('debt')),v('equity')));m('Beaver: working capital / assets',ratio(sub(v('current_assets'),v('current_liabilities')),v('assets')));m('Beaver: total liabilities / assets',ratio(nonnegative(v('liabilities')),v('assets')))
            wc=sub(v('current_assets'),v('current_liabilities'))
            if wc is not None and wc<0:findings.append(end+': negative reported working capital; investigate short-term liquidity.')
            if v('equity') is not None and v('equity')<=0:findings.append(end+': non-positive reported equity; equity-based ratios unavailable.')
        elif st=='PL':
            rev=v('revenue');net=v('net_income');gp=v('gross_profit');op=v('operating_profit');ordinary=v('ordinary_result')
            c('Gross profit',gp,sub(rev,v('cogs')));c('Ordinary result',ordinary,sub(gp,v('opex')));c('Net income from ordinary + other',net,plus(ordinary,v('other_net')))
            for name,x in [('Gross margin',gp),('Operating margin (explicit EBIT)',op),('Ordinary result margin',ordinary),('Reported net margin',net)]:m(name,ratio(x,rev),'ratio')
            for name,a,b in [('Revenue variance',rev,v('budget_revenue')),('COGS variance',v('budget_cogs'),v('cogs')),('Operating expense variance',v('budget_opex'),v('opex')),('Net income variance',net,v('budget_net_income')),('Operating profit variance',op,v('budget_operating_profit'))]:m(name,sub(a,b),'NGN m','Favorable positive')
            m('Interest coverage (explicit EBIT)',ratio(op,v('interest')))
            if net is not None and net<0:findings.append(end+': reported net loss; investigate operating and non-operating drivers.')
            if not any(k.startswith('budget_') for k in vals):findings.append(f'{start} to {end}: budget not supplied; variances unavailable.')
            prior=(dt.date.fromisoformat(start)-dt.timedelta(days=1)).isoformat();opn=balance(prior);closing=balance(end);aa=avg(opn.get('assets'),closing.get('assets'));ae=avg(opn.get('equity'),closing.get('equity'));days=D((dt.date.fromisoformat(end)-dt.date.fromisoformat(start)).days+1)
            if any(x is None or x<=0 for x in (opn.get('assets'),closing.get('assets'))):aa=None
            npm=ratio(net,rev);at=ratio(rev,aa);em=ratio(aa,ae)
            if any(x is None or x<=0 for x in (opn.get('equity'),closing.get('equity'))):ae=None;em=None
            m('ROA (period, average assets)',ratio(net,aa),'ratio');m('ROE (period, average equity)',ratio(net,ae),'ratio');m('DuPont asset turnover',at);m('DuPont equity multiplier',em);m('DuPont ROE',None if any(x is None for x in (npm,at,em)) else npm*at*em,'ratio','Net margin x period turnover x average equity multiplier')
            m('Beaver: cash flow proxy / total liabilities',ratio(plus(net,v('depreciation_amortization')),closing.get('liabilities')),'ratio','Reported net income + D&A; period flow / closing liabilities; not CFO or failure probability')
            m('Beaver: net income / closing assets',ratio(net,closing.get('assets')),'ratio','Period flow / closing assets')
            cycles=[]
            for name,k,den in [('DSO (revenue proxy)','receivables',rev),('DIO','inventory',v('cogs')),('DPO (COGS proxy)','payables',v('cogs'))]:
                q=ratio(avg(opn.get(k),closing.get(k)),den);q=None if q is None else q*days;cycles.append(q);m(name,q,'days')
            m('Cash conversion cycle (proxy)',sub(plus(*cycles[:2]),cycles[2]),'days')
            # Prior comparable contiguous calendar month only; no mixed-window growth.
            sdate=dt.date.fromisoformat(start);edate=dt.date.fromisoformat(end);prev=dt.date.fromisoformat(prior);prev_start=prev.replace(day=1).isoformat()
            pv=groups.get(('PL',prev_start,prior),{}) if sdate.day==1 and edate.day==calendar.monthrange(edate.year,edate.month)[1] and (sdate.year,sdate.month)==(edate.year,edate.month) else {}
            if pv:
                for name,k in [('Revenue growth (MoM)','revenue'),('Net income growth (MoM)','net_income')]:m(name,ratio(sub(v(k),pv.get(k)),pv.get(k)),'ratio')
        else:
            # FX is not presumed zero. Flow-only cash reconciliation requires explicit FX effect (zero allowed).
            c('Cash flow components',v('net_change'),plus(v('cfo'),v('cfi'),v('cff'),v('fx')));c('Cash rollforward',v('closing_cash'),plus(v('opening_cash'),v('net_change')))
            c('Closing cash vs SFP',v('closing_cash'),balance(end).get('cash'))
            if v('cfo') is not None and v('cfo')<0:findings.append(end+': negative operating cash flow; review cash conversion and funding.')
            m('Free cash flow (CFO less capex)',sub(v('cfo'),v('capex')),'NGN m');m('CFO / closing liabilities',ratio(v('cfo'),balance(end).get('liabilities')),'ratio');m('CFO / revenue',ratio(v('cfo'),groups.get(('PL',start,end),{}).get('revenue')),'ratio')
    if not any(x['statement']=='CF' for x in outputs):findings.append('Cash-flow statement not supplied; CFO and cash-flow reconciliation unavailable.')
    if not any(x['statement']=='SFP' for x in outputs):findings.append('SFP not supplied; liquidity, leverage and balance-based returns unavailable.')
    if not any(x['statement']=='PL' for x in outputs):findings.append('Income statement not supplied; profitability unavailable.')
    if any(c['status']=='FAIL' for c in checks):findings.append('One or more reconciliation checks failed; submission is blocked until corrected.')
    if any(c['status']=='NOT_TESTABLE' for c in checks):findings.append('Incomplete reconciliation inputs: NOT_TESTABLE is not a pass.')
    return {'statements':outputs,'ratios':metrics,'checks':checks,'observations':findings,'limitations':['Amounts normalized to NGN millions (six decimals); absolute reconciliation tolerance NGN 2. No annualization or automatic cross-entity consolidation.','Ratios use reported values, not audited IFRS classifications. Net ordinary income is not automatically EBIT.','Average-balance ratios require exact opening and closing SFP dates. Missing or nonpositive denominators produce N/A.','Beaver ratios are descriptive indicators, not a calibrated failure probability. No distress cutoffs applied.','Source mapping and cached figures must be reconciled to retained originals.']}

def canonical_records(records):
    return [{k:r[k] for k in ('statement','start','end','metric','amount')} for r in records]

def evaluate(p,records):
    result=analyze(records)
    try:initial=analyze(map_records(p,p['proposal'],'Initial automatic proposal for comparison.'))['checks']
    except (DocumentError,csv.Error):initial=[]
    failed=[c for c in initial if c['status']=='FAIL']; result['initial_failed_checks']=failed
    current={(c['statement'],c['start'],c['end'],c['check']):c['status'] for c in result['checks']}
    for c in failed:
        key=tuple(c[k] for k in ('statement','start','end','check'))
        if current.get(key) not in ('PASS','FAIL'):
            result['checks'].append({**c,'check':c['check']+' (original failure omitted)'})
            result['observations'].append('A known source reconciliation failure cannot be cleared by omitting its inputs. Correct the source or mapping.')
    return result

def validate_snapshot(data):
    pr=data['statement_provenance'];p={'evidence':pr['evidence'],'unit':pr['unit'],'proposal':pr['proposal']}
    rebuilt=canonical_records(map_records(p,pr['mapping_csv'],pr['note']))
    if rebuilt!=data['source'] or evaluate(p,rebuilt)!=data['analysis'] or any(c['status']=='FAIL' for c in data['analysis']['checks']):
        from pemzi_security.core import IntegrityError
        raise IntegrityError('Statement mapping or financial reconciliation changed.')
