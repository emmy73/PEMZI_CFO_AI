"""Strict monthly management accounts input. Exact decimal money; Step 9 variance cross-check."""
import csv,io,re
from decimal import Decimal, ROUND_HALF_UP
from pemzi_tools.finance import Variance,variance
COLS=('period','revenue','expense','budget_revenue','budget_expense')
Q=Decimal('0.0001'); MAX=Decimal('1000000000')

def parse_csv(text):
    if type(text) is not str or not 1<=len(text.encode('utf-8'))<=100000: raise ValueError('CSV size: 1–100000 bytes')
    reader=csv.reader(io.StringIO(text.lstrip('\ufeff')),strict=True)
    if tuple(next(reader,[]))!=COLS: raise ValueError('Exact CSV header required')
    rows=[]; seen=set()
    for i,row in enumerate(reader,2):
        if len(row)!=5 or not re.fullmatch(r'20\d{2}-(?:0[1-9]|1[0-2])',row[0]) or row[0] in seen: raise ValueError(f'Invalid or duplicate period, row {i}')
        if len(rows)>=120: raise ValueError('Maximum 120 months')
        seen.add(row[0]); vals=[]
        for v in row[1:]:
            if not re.fullmatch(r'\d{1,10}(?:\.\d{1,4})?',v): raise ValueError(f'Invalid nonnegative decimal at row {i}')
            n=Decimal(v)
            if n>MAX: raise ValueError('Money exceeds supported range')
            vals.append(format(n.quantize(Q),'f'))
        rows.append(dict(zip(COLS,[row[0],*vals])))
    if not rows: raise ValueError('No data rows')
    return sorted(rows,key=lambda r:r['period'])

def analyze(rows):
    def compute(r):
        a,e,b,c=[Decimal(r[k]) for k in COLS[1:]]; p=a-e; bp=b-c; rv=a-b; ev=c-e
        for actual,budget,kind,expected in [(a,b,'revenue',rv),(e,c,'expense',ev)]:
            result=variance(Variance(actual=float(actual),budget=float(budget),kind=kind))
            if Decimal(str(result['favorable_variance'])).quantize(Q)!=expected: raise ArithmeticError('STEP 9 reconciliation failed')
        if p-bp!=rv+ev: raise ArithmeticError('Variance bridge failed')
        out={k:format(v,'f') for k,v in [('revenue',a),('expense',e),('budget_revenue',b),('budget_expense',c),('operating_profit',p),('budget_profit',bp),('revenue_variance',rv),('expense_variance',ev),('profit_variance',p-bp)]}
        out['operating_margin_pct']=format((p/a*100).quantize(Q,rounding=ROUND_HALF_UP),'f') if a else None
        out['profit_variance_pct']=format(((p-bp)/bp*100).quantize(Q,rounding=ROUND_HALF_UP),'f') if bp>0 else None
        out['classification']='unfavorable' if p<bp else 'favorable' if p>bp else 'on budget'
        out['period']=r['period']; return out
    monthly=[compute(r) for r in rows]; total=compute({'period':'TOTAL',**{k:format(sum(Decimal(r[k]) for r in rows),'f') for k in COLS[1:]}})
    gaps=[]
    months=[int(r['period'][:4])*12+int(r['period'][5:]) for r in rows]
    if any(b-a!=1 for a,b in zip(months,months[1:])): gaps.append('Reporting months are not contiguous; totals cover supplied months only.')
    observations=[]
    if Decimal(total['revenue_variance'])<0: observations.append('Revenue is below budget. Reconcile volume, pricing and timing against source records.')
    if Decimal(total['expense_variance'])<0: observations.append('Expenses exceed budget. Review cost drivers and supporting approvals; no policy breach is established.')
    if not observations: observations.append('No aggregate unfavorable revenue or expense variance; inspect monthly exceptions before drawing conclusions.')
    return {'unit':'NGN million','monthly':monthly,'total':total,'observations':observations,'limitations':gaps+['Only submitted management-account amounts are analyzed. No independent ledger verification.','No balance sheet or cash-flow data: liquidity, solvency and financial distress are not assessed.','Narrative is rule-generated; causes require human investigation.'], 'status':'DRAFT_FOR_REVIEW'}
