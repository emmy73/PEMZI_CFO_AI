"""Bounded static OOXML cell reader. Never opens Excel or loads non-cell objects."""
import io, re, zipfile, hashlib, posixpath
from defusedxml import ElementTree as ET
from decimal import Decimal, InvalidOperation
from .documents import DocumentError, MAX_FILE
S='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
R='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
P='{http://schemas.openxmlformats.org/package/2006/relationships}'
CT='{http://schemas.openxmlformats.org/package/2006/content-types}'
REL=R[1:-1]+'/'
MAX_STATIC_ROWS=2500
MAX_STATIC_CELLS=18000
MAX_STATIC_BYTES=460000
NUM=re.compile(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d{1,3})?\Z')

def numeric(value):
    if not isinstance(value,str) or len(value)>80 or not NUM.fullmatch(value):return False
    try:
        n=Decimal(value); return n.is_finite() and abs(n)<=Decimal('1e18') and (n==0 or n.adjusted()>=-18)
    except InvalidOperation:return False

def colnum(s):
    n=0
    for x in s:n=n*26+ord(x)-64
    return n

def read_static(raw,ext):
    if type(raw) is not bytes or not 1<=len(raw)<=MAX_FILE or ext not in ('.xlsx','.xlsm'):raise DocumentError('Invalid static workbook or file limit.')
    rows=[]; warnings=[]; count=0; formulas=0; missing=0; ignored=[]; seen=set()
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            info=z.infolist(); names={i.filename for i in info}
            if len(info)>1500 or len(names)!=len(info) or len({n.casefold() for n in names})!=len(names) or sum(i.file_size for i in info)>24*1024*1024:raise DocumentError('Office package exceeds static safety limits.')
            for i in info:
                n=i.filename
                if i.flag_bits&1 or i.file_size>8*1024*1024 or '\\' in n or n.startswith('/') or '..' in n.split('/') or ':' in n:raise DocumentError('Encrypted, oversized or unsafe Office package part.')
            def xml(n):
                if n not in names:raise DocumentError('Required Office package part missing.')
                seen.add(n);return ET.fromstring(z.read(n),forbid_dtd=True,forbid_entities=True,forbid_external=True)
            types=xml('[Content_Types].xml');wb=xml('xl/workbook.xml');rel=xml('xl/_rels/workbook.xml.rels')
            main={' .xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml',' .xlsm':'application/vnd.ms-excel.sheet.macroEnabled.main+xml'}[' '+ext]
            if wb.tag!=S+'workbook' or rel.tag!=P+'Relationships' or types.tag!=CT+'Types' or not any(x.tag==CT+'Override' and x.get('PartName')=='/xl/workbook.xml' and x.get('ContentType')==main for x in types):raise DocumentError('Workbook type does not match extension.')
            rels={}
            for x in rel:
                rid=x.get('Id');kind=x.get('Type');target=x.get('Target','')
                if not rid or rid in rels:raise DocumentError('Ambiguous workbook relationships.')
                rels[rid]=(kind,target,x.get('TargetMode','Internal'))
            def target_for(item,kind,pattern):
                typ,t,mode=item
                if typ!=REL+kind or mode!='Internal' or '\\' in t or ':' in t or '..' in t.split('/'):raise DocumentError('Unsupported cell-source relationship.')
                p=t.lstrip('/') if t.startswith('/') else posixpath.join('xl',t)
                if not re.fullmatch(pattern,p):raise DocumentError('Unsupported cell-source path.')
                return p
            strings=[]; sr=[v for v in rels.values() if v[0]==REL+'sharedStrings']
            if len(sr)>1:raise DocumentError('Ambiguous shared strings.')
            def string(node):
                if node is None:return ''
                return ''.join(x.text or '' for x in node.iter(S+'t'))
            if sr:
                ss=xml(target_for(sr[0],'sharedStrings',r'xl/sharedStrings\.xml'))
                if ss.tag!=S+'sst':raise DocumentError('Invalid shared strings.')
                strings=[string(x) for x in ss.findall(S+'si')]
                if len(strings)>MAX_STATIC_CELLS or any(len(x)>4000 for x in strings):raise DocumentError('Shared strings exceed review limits.')
            sheets=wb.find(S+'sheets'); names_used=set(); paths=set()
            if sheets is None or not 1<=len(sheets)<=40:raise DocumentError('Workbook exceeds sheet limit.')
            for sh in sheets:
                title=sh.get('name','');rid=sh.get(R+'id')
                if not title or len(title)>100 or title.casefold() in names_used or rid not in rels:raise DocumentError('Invalid sheet identifier.')
                names_used.add(title.casefold()); item=rels[rid]
                if item[0]!=REL+'worksheet':warnings.append('Non-worksheet sheet ignored.');continue
                path=target_for(item,'worksheet',r'xl/worksheets/sheet\d+\.xml')
                if path in paths:raise DocumentError('Duplicate worksheet reference.')
                paths.add(path);root=xml(path)
                if root.tag!=S+'worksheet':raise DocumentError('Invalid worksheet XML.')
                data=root.find(S+'sheetData')
                if data is None:continue
                last=0
                for row in data.findall(S+'row'):
                    rn=int(row.get('r','0'))
                    if not last<rn<=1048576:raise DocumentError('Invalid worksheet row ordering.')
                    last=rn; cells=[]; prev=0
                    for c in row.findall(S+'c'):
                        match=re.fullmatch(r'([A-Z]{1,3})([1-9]\d{0,6})',c.get('r',''))
                        if not match or int(match[2])!=rn:raise DocumentError('Invalid cell reference.')
                        col=colnum(match[1]);
                        if not prev<col<=16384:raise DocumentError('Duplicate or unordered cell.')
                        prev=col;v=c.findtext(S+'v');t=c.get('t','n');f=c.find(S+'f'); k='number'
                        if f is not None:
                            formulas+=1
                            if t=='n' and numeric(v):k='cached'
                            else:missing+=1;v='[formula result unavailable/non-numeric]';k='unavailable'
                        elif t=='s':
                            if v is None or not re.fullmatch(r'\d{1,6}',v) or int(v)>=len(strings):raise DocumentError('Invalid shared-string reference.')
                            v=strings[int(v)];k='text'
                        elif t=='inlineStr':v=string(c.find(S+'is'));k='text'
                        elif t in ('str','d'):k='text'
                        elif t in ('b','e'):k='unavailable';v='[non-financial cell]'
                        elif t!='n':raise DocumentError('Unsupported cell data type.')
                        elif v is not None and not numeric(v):raise DocumentError('Invalid numeric cell.')
                        if v is None or v=='':continue
                        if len(v)>4000:raise DocumentError('Cell exceeds review limit.')
                        count+=1;cells.append([col,v,k])
                    if cells:rows.append({'sheet':title,'row':rn,'cells':cells,'hidden':sh.get('state','visible')!='visible'})
                    if len(rows)>MAX_STATIC_ROWS or count>MAX_STATIC_CELLS:raise DocumentError('Static workbook exceeds row/cell review limit.')
            ignored=[n for n in names-seen if not n.endswith('/')]
            active=sum(any(x in n.lower() for x in ('/activex/','/embeddings/','vbaproject','externallinks/','connections.xml')) for n in ignored)
            if active:warnings.append(f'{active} active/linked/embedded package parts excluded; none opened.')
            if formulas:warnings.append(f'{formulas} formula cells observed; {formulas-missing} numeric cached values retained; {missing} unavailable/non-numeric. Cached values may be stale. No formulas evaluated.')
            warnings.append('Only worksheet cells and shared strings read. Styles, controls, objects, hyperlinks, connections and other package parts excluded. Numeric Excel date serials require manual period mapping.')
    except DocumentError:raise
    except Exception as exc:raise DocumentError('Invalid or unsupported static workbook package.') from exc
    if not rows:raise DocumentError('No static worksheet cells extracted.')
    return {'rows':rows,'warnings':warnings,'source_sha256':hashlib.sha256(raw).hexdigest(),'format':ext,'formula_cells':formulas,'cached_numeric':formulas-missing,'ignored_parts':len(ignored)}
