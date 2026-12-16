"""Approved financial statement dashboard and export views."""
import io,json
from decimal import Decimal
from xml.sax.saxutils import escape
from .statements import METRICS

def flat(a):
    return [{'Statement':s['statement'],'Start':s['start'],'End':s['end'],'Metric':METRICS[s['statement']][k],'Amount (NGN m)':v} for s in a['statements'] for k,v in s['values'].items()]

def readable(v):return 'N/A' if v is None else str(v)

def dashboard(data,full=True):
    from .web import esc,table,metric
    a=data['analysis'];latest={}
    for s in a['statements']:
        if s['statement'] not in latest or s['end']>latest[s['statement']]['end']:latest[s['statement']]=s
    cards=[]
    for st,fields in [('PL',('revenue','net_income')),('SFP',('assets','equity')),('CF',('cfo','closing_cash'))]:
        if st in latest:
            q=latest[st]
            for k in fields:
                v=q['values'].get(k);cards.append(metric(METRICS[st][k]+' · '+q['end'], 'N/A' if v is None else f'{Decimal(v):,.2f} NGN m'))
    c=''.join(cards);counts={k:sum(x['status']==k for x in a['checks']) for k in ('PASS','FAIL','NOT_TESTABLE')}
    body='<h2>Comprehensive financial intelligence</h2><div class="grid">'+c+''.join(metric(k,v) for k,v in counts.items())+'</div><h3>Executive observations</h3>'+''.join('<p>'+esc(x)+'</p>' for x in a['observations']+a['limitations'])
    # Reported PL period trend, signed bars with exact labels; no annualization or summing cumulative totals.
    pl=[s for s in a['statements'] if s['statement']=='PL' and s['values'].get('net_income') is not None]
    if pl:
        maxv=max(Decimal(1),*(abs(Decimal(s['values']['net_income'])) for s in pl));body+='<h3>Reported net income by selected period (NGN m)</h3>'
        for s in pl:
            v=Decimal(s['values']['net_income']);body+=f'<p>{esc(s["start"])} to {esc(s["end"])} · {v:,.2f}</p><div class="bar"><div class="fill {"bad" if v<0 else ""}" style="width:{abs(v)/maxv*100:.3f}%"></div></div>'
    body+='<h3>Reconciliation</h3>'+table(a['checks'],['statement','start','end','check','reported','expected','gap','status'])
    if a.get('initial_failed_checks'):body+='<h3>Original proposal — reconciliation exceptions</h3><p>Reviewer must verify any corrected mapping against the original.</p>'+table(a['initial_failed_checks'],['statement','start','end','check','gap','status'])
    if full:body+='<h3>Mapped financial statements</h3>'+table(flat(a),['Statement','Start','End','Metric','Amount (NGN m)'])+'<h3>Financial ratios, DuPont and Beaver indicators</h3><p>Ratio values are decimal ratios, not percentages. N/A means unavailable or undefined.</p>'+table([{**r,'value':readable(r['value'])} for r in a['ratios']],['statement','start','end','metric','value','unit','basis'])
    return body

def render_statement(asset,fmt):
    d=asset['data'];a=d['analysis'];pr=d['statement_provenance'];b=io.BytesIO()
    if fmt=='json':return json.dumps(asset,indent=2,ensure_ascii=False).encode(),'application/json'
    meta=[('Status','Approved internal management draft; partial inputs possible; not statutory assurance'),('Case',asset['id']),('Fingerprint',asset['fp']),('Reviewer',d['review']['by']),('Units','NGN millions; ratio values are decimal ratios, not percentages'),('Reconciliation note',pr['note'])]+[(x['id']+' '+x['format'],x['source_sha256']) for x in pr['sources']]
    tables=[('Statements',['Statement','Start','End','Metric','Amount (NGN m)'],flat(a)),('Ratios',['statement','start','end','metric','value','unit','basis'],a['ratios']),('Reconciliation',['statement','start','end','check','reported','expected','gap','status'],a['checks'])]
    if a.get('initial_failed_checks'):tables.append(('Original failures',['statement','start','end','check','reported','expected','gap','status'],a['initial_failed_checks']))
    if fmt=='xlsx':
        from openpyxl import Workbook
        from openpyxl.styles import Font,PatternFill,Alignment
        from openpyxl.utils import get_column_letter
        w=Workbook();w.remove(w.active)
        def add(name,headers,rows,numeric_cols=()):
            s=w.create_sheet(name);s.append(headers)
            for row in rows:
                vals=[]
                for k in headers:
                    v=row.get(k);vals.append(float(Decimal(v)) if k in numeric_cols and v is not None else readable(v))
                s.append(vals)
                for cell in s[s.max_row]:
                    if isinstance(cell.value,str):cell.data_type='s' # never emit source-derived formulas
                    elif isinstance(cell.value,float):cell.number_format='#,##0.000000;[Red](#,##0.000000)'
            s.freeze_panes='A2';s.auto_filter.ref=s.dimensions
            for cell in s[1]:cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='143C4B')
            for i,k in enumerate(headers,1):s.column_dimensions[get_column_letter(i)].width=48 if k.lower() in ('metric','check','basis','value text','source label') else 23
        for name,headers,rows in tables:add(name,headers,rows,('Amount (NGN m)','value','reported','expected','gap'))
        add('Executive notes',['Category','Value text'],[{'Category':k,'Value text':v} for k,v in meta]+[{'Category':'Observation','Value text':v} for v in a['observations']]+[{'Category':'Limitation','Value text':v} for v in a['limitations']]+[{'Category':'Source warning','Value text':v} for v in pr['warnings']]);w['Executive notes'].column_dimensions['B'].width=110
        add('Source mapping',['statement','start','end','metric','amount','ref','sign','cached'],pr['mapped'],('amount',))
        w.save(b);return b.getvalue(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    if fmt=='docx':
        from docx import Document
        from docx.shared import Pt
        ddoc=Document();ddoc.styles['Normal'].font.name='Century Gothic';ddoc.styles['Normal'].font.size=Pt(12);ddoc.add_heading('PEMZI | Executive financial intelligence',0)
        for k,v in meta:ddoc.add_paragraph(k+': '+str(v))
        ddoc.add_heading('Executive observations and limitations',1)
        for v in a['observations']+a['limitations']+pr['warnings']:ddoc.add_paragraph(v)
        for name,headers,rows in tables:
            ddoc.add_heading(name,1);t=ddoc.add_table(rows=1,cols=len(headers));t.style='Light Shading Accent 1'
            for i,k in enumerate(headers):t.rows[0].cells[i].text=k
            for row in rows:
                cells=t.add_row().cells
                for i,k in enumerate(headers):cells[i].text=readable(row.get(k))
        ddoc.add_paragraph('Source-cell mapping and full evidence are available in approved JSON.');ddoc.save(b);return b.getvalue(),'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    if fmt=='pdf':
        from reportlab.platypus import SimpleDocTemplate,Paragraph,Table,TableStyle
        from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
        from reportlab.lib.pagesizes import landscape,A4
        from reportlab.lib import colors
        styles=getSampleStyleSheet();tiny=ParagraphStyle('cell',fontSize=8,leading=10);story=[Paragraph('PEMZI | Executive financial intelligence',styles['Title'])]
        for k,v in meta:story.append(Paragraph(escape(k+': '+str(v)),styles['Normal']))
        story.append(Paragraph('Executive observations and limitations',styles['Heading2']))
        for v in a['observations']+a['limitations']+pr['warnings']:story.append(Paragraph(escape(v),styles['Normal']))
        widths={'Statements':[50,76,76,340,170],'Ratios':[45,70,70,220,96,65,200],'Reconciliation':[45,70,70,185,95,95,95,85],'Original failures':[45,70,70,185,95,95,95,85]}
        for name,headers,rows in tables:
            story.append(Paragraph(name,styles['Heading2']));t=Table([[Paragraph(escape(k),tiny) for k in headers]]+[[Paragraph(escape(readable(row.get(k))),tiny) for k in headers] for row in rows],repeatRows=1,colWidths=widths[name]);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#D6E7E8')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#EFF5F5')]),('VALIGN',(0,0),(-1,-1),'TOP')]));story.append(t)
        SimpleDocTemplate(b,pagesize=landscape(A4),leftMargin=30,rightMargin=30,topMargin=30,bottomMargin=30).build(story);return b.getvalue(),'application/pdf'
    raise ValueError('Unsupported report format')
