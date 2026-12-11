"""Excel writer used at runtime on the user's workstation (no Excel installation required)."""
import io, json
import xlsxwriter
from .cases import CASES
from .evaluation import summarize, WEIGHTS, THRESHOLDS


def excel_report(report):
    stream=io.BytesIO()
    wb=xlsxwriter.Workbook(stream,{'in_memory':True,'strings_to_formulas':False,'strings_to_urls':False,'strings_to_numbers':False})
    header=wb.add_format({'bold':True,'bg_color':'#123A4B','font_color':'#FFFFFF','text_wrap':True,'valign':'vcenter','font_name':'Century Gothic','font_size':12})
    body=wb.add_format({'valign':'top','font_name':'Century Gothic','font_size':12})
    wrap=wb.add_format({'valign':'top','text_wrap':True,'font_name':'Century Gothic','font_size':12})
    num=wb.add_format({'num_format':'0.00','font_name':'Century Gothic','font_size':12})
    usd=wb.add_format({'num_format':'$0.000000','font_name':'Century Gothic','font_size':12})
    green=wb.add_format({'font_color':'#166534','bg_color':'#DCFCE7'})
    red=wb.add_format({'font_color':'#991B1B','bg_color':'#FEE2E2'})
    def table(name,rows,cols=None,widths=None):
        ws=wb.add_worksheet(name); cols=cols or (list(rows[0]) if rows else ['No data']); widths=widths or {}
        ws.freeze_panes(1,0);ws.set_row(0,34);ws.hide_gridlines(2)
        for j,k in enumerate(cols):
            ws.write(0,j,k,header);ws.set_column(j,j,widths.get(k, min(34,max(15,len(k)+2))))
        for i,r in enumerate(rows,1):
            for j,k in enumerate(cols):
                v=r.get(k)
                if isinstance(v,(dict,list,tuple)): v=json.dumps(v,ensure_ascii=False)
                if isinstance(v,str): ws.write_string(i,j,v[:32767],wrap if widths.get(k,0)>30 else body)
                elif v is None: ws.write_blank(i,j,None,body)
                elif isinstance(v,bool): ws.write_boolean(i,j,v,body)
                else: ws.write_number(i,j,v,usd if 'usd' in k else num if isinstance(v,float) else body)
            if name in ('Attempts','Human Review','Reference Cases'): ws.set_row(i,45)
        if rows: ws.autofilter(0,0,len(rows),len(cols)-1)
        return ws,cols
    summary=summarize(report)
    overview=[{'item':'Run ID','value':report['run_id']},{'item':'Mode','value':report['mode'].upper()},
              {'item':'Status','value':'MOCK FIXTURES — NOT MODEL EVIDENCE' if report['mode']!='live' else 'Synthetic development benchmark — not production certification'},
              {'item':'Started UTC','value':report['started_at']},{'item':'Finished UTC','value':report['finished_at']},
              {'item':'Attempts completed','value':len(report['runs'])},{'item':'Attempts planned','value':report['planned_attempts']},
              {'item':'Ranking','value':'Only ELIGIBLE live models receive a rank. Blank scores mean missing data or review.'},
              {'item':'Cost','value':'USD estimated. Full cloud input rate; local power and allocation assumptions. Unknown usage is not zero.'},
              {'item':'Limitations','value':'Automated checks are not comprehensive hallucination detection. Human review of every schema-valid output is mandatory.'},
              {'item':'Protocol SHA256','value':report['protocol_sha256']},
              {'item':'Pricing source','value':'https://platform.openai.com/pricing/'},
              {'item':'Ollama source','value':'https://docs.ollama.com/capabilities/structured-outputs'}]
    table('Read Me',overview,widths={'item':28,'value':100})
    ws,cols=table('Model Ranking',summary,widths={'model':23,'status':30,'reasons':80})
    if summary:
        col=cols.index('status');ws.conditional_format(1,col,len(summary),col,{'type':'text','criteria':'containing','value':'REJECTED','format':red})
        ws.conditional_format(1,col,len(summary),col,{'type':'text','criteria':'containing','value':'ELIGIBLE','format':green})
        # Technical score only; weighted scores may be missing pending review.
        chart=wb.add_chart({'type':'column'}); tech=cols.index('technical_score')
        chart.add_series({'name':'Technical score (not acceptance)','categories':['Model Ranking',1,0,len(summary),0],
                          'values':['Model Ranking',1,tech,len(summary),tech],'fill':{'color':'#167C80'}})
        chart.set_y_axis({'min':0,'max':100});chart.set_title({'name':'Technical score / 100'});chart.set_legend({'none':True});ws.insert_chart(len(summary)+4,0,chart)
    attempt_cols=['id','model','actual_model','case_id','repeat','at','schema','accuracy','grounding','risk','critical','flags','seconds','input_tokens','output_tokens','cached_tokens','cost_usd','completion_reason','error','summary','recommendations','answer','raw']
    table('Attempts',report['runs'],attempt_cols,{'id':40,'model':23,'actual_model':25,'critical':40,'flags':40,'error':45,'summary':60,'recommendations':60,'answer':70,'raw':70})
    reviews=[dict(id=r['id'],model=r['model'],case_id=r['case_id'],status='not applicable' if not r['schema'] else 'reviewed' if r.get('review') else 'pending',**(r.get('review') or {})) for r in report['runs']]
    table('Human Review',reviews,['id','model','case_id','status','reviewer','supported','recommendation','notes'],{'id':40,'notes':75})
    refs=[dict(case_id=c.id,name=c.name,revenue=c.revenue,cost=c.cost,current_assets=c.assets,current_liabilities=c.liabilities,**c.metrics(),profitability=c.reference()['profitability'],liquidity=c.reference()['liquidity'],risks=c.reference()['risks'],evidence=c.reference()['evidence'],guidance=c.guidance,note=c.note) for c in CASES]
    table('Reference Cases',refs,widths={'name':38,'guidance':70,'note':65,'risks':45,'evidence':45})
    settings=[{'parameter':k,'value':v} for k,v in report['config'].items()]+[{'parameter':'weight_'+k,'value':v} for k,v in WEIGHTS.items()]+[{'parameter':'threshold_'+k,'value':v} for k,v in THRESHOLDS.items()]+[{'parameter':'package_'+k,'value':v} for k,v in report['packages'].items()]+[{'parameter':'platform','value':report['platform']},{'parameter':'Python','value':report['python']}]
    table('Configuration',settings,widths={'parameter':35,'value':70})
    wb.close();return stream.getvalue()
