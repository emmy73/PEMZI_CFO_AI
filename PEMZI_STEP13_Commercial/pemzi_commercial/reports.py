"""In-memory authorized report exports; values taken from approved snapshot."""
import io,json
from decimal import Decimal
from xml.sax.saxutils import escape
FIELDS=('period','revenue','expense','budget_revenue','budget_expense','operating_profit','budget_profit','revenue_variance','expense_variance','profit_variance','operating_margin_pct','profit_variance_pct','classification')
LABELS=('Period','Revenue','Expense','Budget revenue','Budget expense','Operating profit','Budget profit','Revenue variance (F+)','Expense variance (F+)','Profit variance (F+)','Operating margin %','Profit variance %','Classification')
def render(asset,fmt):
    data=asset['data']; a=data['analysis']; rows=a['monthly']+[a['total']]; b=io.BytesIO()
    meta=[('Report status','Approved for internal draft use; professional review before circulation'),('Case ID',asset['id']),('Source fingerprint',asset['fp']),('Reviewed by',data['review']['by']),('Units','NGN million; percentage columns in percentage points'),('Audience preference',data.get('preferences',{}).get('report_audience','Not specified'))]
    if 'document_provenance' in data:
        pr=data['document_provenance'];meta.extend([('Source manifest SHA-256' if pr['format']=='batch' else 'Source document SHA-256',pr['source_sha256']),('Source format / units',pr['format']+' / '+pr['source_unit']),('Document reconciliation','Analyst-attested; independently compare against retained original. Evidence in approved JSON record.')])
        for source in pr.get('sources',[]):meta.append(('Source '+source['id']+' '+source['format']+' SHA-256',source['source_sha256']))
    if fmt=='json': return json.dumps(asset,indent=2,ensure_ascii=False).encode(),'application/json'
    if fmt=='xlsx':
        from openpyxl import Workbook
        from openpyxl.styles import Font,PatternFill,Alignment
        from openpyxl.utils import get_column_letter
        w=Workbook(); s=w.active;s.title='Performance'; s.append(LABELS)
        for r in rows: s.append([r[k] if k in ('period','classification') or r[k] is None else float(Decimal(r[k])) for k in FIELDS])
        s.freeze_panes='B2'; s.auto_filter.ref=f'A1:M{len(rows)}'
        for cell in s[1]: cell.font=Font(bold=True,color='FFFFFF'); cell.fill=PatternFill('solid',fgColor='143C4B'); cell.alignment=Alignment(wrap_text=True,vertical='center')
        s.row_dimensions[1].height=34
        for i in range(1,14): s.column_dimensions[get_column_letter(i)].width=22 if i>1 else 15
        for row in s.iter_rows(min_row=2,min_col=2,max_col=12):
            for cell in row: cell.number_format='#,##0.0000;[Red](#,##0.0000);–'
        for cell in s[s.max_row]: cell.font=Font(bold=True,color='143C4B'); cell.fill=PatternFill('solid',fgColor='E1F0EF')
        info=w.create_sheet('Review and limitations'); info.column_dimensions['A'].width=28; info.column_dimensions['B'].width=110
        for k,v in meta: info.append([k,v])
        for t in a['observations']: info.append(['Observation',t])
        for t in a['limitations']: info.append(['Limitation',t])
        for row in info:
            row[0].font=Font(bold=True,color='143C4B'); row[1].alignment=Alignment(wrap_text=True); info.row_dimensions[row[0].row].height=34
        w.save(b); return b.getvalue(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    compact=('period','revenue','expense','operating_profit','budget_profit','profit_variance','operating_margin_pct')
    headers=['Period','Revenue','Expense','Op. profit','Budget profit','Profit var.','Margin %']
    def show(x): return 'N/A' if x is None else x
    if fmt=='docx':
        from docx import Document
        from docx.shared import Pt,RGBColor
        d=Document(); style=d.styles['Normal']; style.font.name='Century Gothic'; style.font.size=Pt(12)
        d.add_heading('PEMZI | Financial performance',0)
        for k,v in meta: d.add_paragraph(f'{k}: {v}')
        table=d.add_table(rows=1,cols=len(headers)); table.style='Light Shading Accent 1'
        for i,v in enumerate(headers): table.rows[0].cells[i].text=v
        for r in rows:
            cells=table.add_row().cells
            for i,k in enumerate(compact): cells[i].text=show(r[k])
        for name in ('observations','limitations'):
            d.add_heading(name.title(),level=1)
            for t in a[name]: d.add_paragraph(t)
        d.save(b); return b.getvalue(),'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    if fmt=='pdf':
        from reportlab.platypus import SimpleDocTemplate,Paragraph,Table,TableStyle,Spacer
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.pagesizes import A4,landscape
        styles=getSampleStyleSheet(); story=[Paragraph('PEMZI | Financial performance',styles['Title'])]
        for k,v in meta: story.append(Paragraph(escape(f'{k}: {v}'),styles['Normal']))
        story.append(Spacer(1,12)); t=Table([headers]+[[show(r[k]) for k in compact] for r in rows],repeatRows=1,colWidths=[95,105,105,105,105,105,75]); t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#143C4B')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('FONTSIZE',(0,0),(-1,-1),9),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#EAF3F3')]),('ALIGN',(1,1),(-1,-1),'RIGHT'),('BOTTOMPADDING',(0,0),(-1,-1),6)])); story.append(t)
        for name in ('observations','limitations'):
            story.append(Paragraph(name.title(),styles['Heading2']))
            for v in a[name]: story.append(Paragraph(escape(v),styles['Normal']))
        SimpleDocTemplate(b,pagesize=landscape(A4),leftMargin=30,rightMargin=30,topMargin=30,bottomMargin=30).build(story); return b.getvalue(),'application/pdf'
    raise ValueError('Unsupported report format')
