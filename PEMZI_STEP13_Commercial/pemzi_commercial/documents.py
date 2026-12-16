"""Bounded local financial-document extraction. No AI, formula execution or guessing.
Original source is not retained by the application. Preview evidence is encrypted and
bound to the session; only explicitly reconciled rows enter the existing finance engine.
"""
import base64, csv, hashlib, hmac, io, json, os, re, subprocess, sys, threading, zipfile
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from defusedxml import ElementTree as ET
from .finance import COLS, parse_csv

MAX_FILE = 4 * 1024 * 1024
MAX_FILES = 5
MAX_BATCH = 16 * 1024 * 1024
MAX_EVIDENCE = 48000
MAX_ROWS = 1000
MAX_CELLS = 60
MAX_PAGES = 50
MAX_PROOF = 100000
FORMATS = ('.csv','.tsv','.txt','.json','.xlsx','.docx','.pptx','.pdf','.doc')
UNITS = {'NGN': Decimal('1000000'), 'NGN thousands': Decimal('1000'), 'NGN millions': Decimal('1')}
ALIASES = {
    'period': ('period','month','reporting month'),
    'revenue': ('revenue','actual revenue','total revenue'),
    'expense': ('expense','operating expense','operating expenses','actual operating expenses','actual expense','actual expenses'),
    'budget_revenue': ('budget revenue','budgeted revenue','revenue budget'),
    'budget_expense': ('budget expense','budget expenses','budgeted operating expenses','budget operating expenses','operating expenses budget','budgeted expenses'),
}
LOOKUP = {a:k for k,aliases in ALIASES.items() for a in aliases}
MONTH = re.compile(r'20\d{2}-(?:0[1-9]|1[0-2])\Z')
NUM = re.compile(r'(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?\Z')
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
P = '{http://schemas.openxmlformats.org/presentationml/2006/main}'
S = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
SLOTS = threading.BoundedSemaphore(1)

class DocumentError(ValueError): pass

def clean(v):
    if v is None:return ''
    if isinstance(v, (date, datetime)):
        return v.strftime('%Y-%m') if v.day == 1 else v.isoformat()
    if isinstance(v, bool):return str(v)
    return str(v).strip()

def key(v):return LOOKUP.get(re.sub(r'\s+',' ',v.casefold().replace('_',' ').strip()))

def amount(v,unit):
    if len(v)>40 or not NUM.fullmatch(v):raise DocumentError('Non-explicit or negative amount; manual review needed.')
    n=Decimal(v.replace(',',''))/UNITS[unit]
    if n!=n.quantize(Decimal('0.0001')):raise DocumentError('Conversion exceeds four decimal places in NGN millions; review precision.')
    return format(n.quantize(Decimal('0.0001')),'f')

def csv_text(rows):
    b=io.StringIO(newline=''); w=csv.writer(b,lineterminator='\n');w.writerow(COLS)
    for r in rows:w.writerow([r[k] for k in COLS])
    return b.getvalue()

class Evidence:
    def __init__(self):self.rows=[];self.warnings=[];self.size=0
    def add(self,group,locator,cells):
        cells=[clean(x) for x in cells]
        if not any(cells):return
        if len(cells)>MAX_CELLS or any(len(c)>4000 for c in cells):raise DocumentError('A row is too wide or contains too much text. Split the document.')
        row={'id':f'E{len(self.rows)+1:04d}','group':group,'locator':locator,'cells':cells}
        self.size+=len(json.dumps(row,ensure_ascii=False).encode())
        if len(self.rows)>=MAX_ROWS or self.size>MAX_EVIDENCE:raise DocumentError('Extracted evidence exceeds the review limit. Split the document.')
        self.rows.append(row)

class Package:
    """Reject oversized, encrypted, macro-enabled or structurally ambiguous ZIPs."""
    def __init__(self,raw,ext):
        self.z=zipfile.ZipFile(io.BytesIO(raw)); info=self.z.infolist(); names=[i.filename for i in info]
        if len(info)>1500 or len(set(names))!=len(names) or sum(i.file_size for i in info)>24*1024*1024:raise DocumentError('Office package exceeds safety limits.')
        self.warnings=[]
        relbase='http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
        for i in info:
            n=i.filename.lower()
            if i.flag_bits&1:raise DocumentError('Encrypted Office ZIP entry; save an authorized unencrypted copy.')
            if i.file_size>8*1024*1024:raise DocumentError('An Office package part exceeds 8 MiB uncompressed. Split or simplify the document.')
            if '\\' in n or n.startswith('/') or '..' in n.split('/'):raise DocumentError('Unsafe Office package path.')
            if 'vbaproject' in n or '/activex/' in n or '/embeddings/' in n:raise DocumentError('Macro, ActiveX or embedded Office object detected. Use a clean values-only copy.')
            if 'externallinks/' in n and ext!='.xlsx':raise DocumentError('External Office links not supported in this format.')
            if n.endswith(('.xml','.rels')):
                root=ET.fromstring(self.z.read(i),forbid_dtd=True)
                if ext=='.xlsx' and 'externallinks/' in n and n.endswith('.xml'):
                    if root.tag!=S+'externalLink' or any(child.tag!=S+'externalBook' for child in root) or any(x.tag in (S+'ddeLink',S+'oleLink') for x in root.iter()):raise DocumentError('DDE, OLE or unrecognized external workbook content is blocked.')
                    self.warnings.append('External workbook link metadata ignored; linked values are not retrieved or trusted.')
                if n.endswith('.rels'):
                    for r in root:
                        if r.get('TargetMode','').casefold()!='external':continue
                        kind=r.get('Type','')
                        if ext=='.xlsx' and (kind==relbase+'hyperlink' or (kind==relbase+'externalLinkPath' and re.fullmatch(r'xl/externallinks/_rels/externallink\d+\.xml\.rels',n))):
                            self.warnings.append('External spreadsheet hyperlink or workbook target ignored; no external target is opened.')
                        else:raise DocumentError('Unsupported external Office relationship; export a clean local copy.')
        expected={'.xlsx':'xl/workbook.xml','.docx':'word/document.xml','.pptx':'ppt/presentation.xml'}[ext]
        if expected not in names or '[Content_Types].xml' not in names:raise DocumentError('File content does not match the Office extension.')
        ct=self.z.read('[Content_Types].xml').lower()
        if b'macroenabled' in ct:raise DocumentError('Macro-enabled documents not supported.')
        self.names=names
    def xml(self,n):return ET.fromstring(self.z.read(n),forbid_dtd=True)

def lines(e,text,group,label,layout=False):
    for i,line in enumerate(text.splitlines(),1):
        if not line.strip():continue
        if '\t' in line: cells=line.split('\t')
        elif '|' in line:cells=line.strip().strip('|').split('|')
        elif layout:cells=re.split(r' {2,}',line.strip())
        else:cells=[line.strip()]
        e.add(group,f'{label}, line {i}',cells)

def word(e,pkg):
    root=pkg.xml('word/document.xml'); body=root.find(W+'body')
    if body is None:raise DocumentError('No document body.')
    table=0; para=0
    def txt(node):return ' '.join(''.join(t.text or '' for t in p.iter(W+'t')) for p in node.iter(W+'p'))
    for node in body:
        if node.tag==W+'tbl':
            table+=1
            for j,r in enumerate(node.findall(W+'tr'),1):
                e.add(f'word table {table}',f'Word table {table}, row {j}',[txt(c) for c in r.findall(W+'tc')])
        elif node.tag==W+'p':
            para+=1; e.add('word paragraphs',f'Word paragraph {para}',[''.join(t.text or '' for t in node.iter(W+'t'))])
    e.warnings.append('Word body text and top-level tables only; headers, footers, tracked changes, images and embedded objects are not interpreted.')

def slides(e,pkg):
    names=sorted((n for n in pkg.names if re.fullmatch(r'ppt/slides/slide\d+\.xml',n)),key=lambda n:int(re.search(r'(\d+)\.xml',n)[1]))
    if len(names)>MAX_PAGES:raise DocumentError('Maximum 50 slides.')
    for n in names:
        root=pkg.xml(n); slide=re.search(r'(\d+)\.xml',n)[1]
        for j,t in enumerate(root.iter(A+'tbl'),1):
            for k,r in enumerate(t.findall(A+'tr'),1):
                e.add(f'slide {slide} table {j}',f'Slide part {slide}, table {j}, row {k}',[' '.join(''.join(x.text or '' for x in p.iter(A+'t')) for p in c.iter(A+'p')) for c in r.findall(A+'tc')])
        for j,sh in enumerate(root.iter(P+'sp'),1):
            for k,p in enumerate(sh.iter(A+'p'),1):e.add(f'slide {slide} text',f'Slide part {slide}, shape {j}, paragraph {k}',[''.join(t.text or '' for t in p.iter(A+'t'))])
    e.warnings.append('PowerPoint text and tables only; slide-part numbers may differ from displayed slide order. Charts, notes and images are not interpreted.')

def workbook(e,raw):
    from openpyxl import load_workbook
    w=load_workbook(io.BytesIO(raw),read_only=True,data_only=False,keep_links=False)
    try:
        if len(w.worksheets)>40:raise DocumentError('Maximum 40 worksheets.')
        for s in w.worksheets:
            if s.sheet_state!='visible':
                e.warnings.append('Hidden worksheet omitted: '+s.title);continue
            if not s.max_row or not s.max_column or s.max_row>2000 or s.max_column>MAX_CELLS:raise DocumentError('Worksheet dimensions exceed review limits; export a smaller range.')
            for i,row in enumerate(s.iter_rows(values_only=True),1):
                cells=list(row)
                while cells and cells[-1] is None:cells.pop()
                e.add('worksheet '+s.title,f'Worksheet {s.title}, row {i}',cells)
    finally:w.close()
    e.warnings.append('Formulas are displayed literally, never executed or replaced by cached results. Reconcile against a verified values-only export. Hidden worksheets are excluded.')

def legacy_doc(e,raw):
    # Explicit operator opt-in; not a sandbox. No Office macro execution.
    import tempfile
    path=os.environ.get('PEMZI_ANTIWORD_EXE','')
    if not path or not Path(path).is_absolute() or not Path(path).is_file():raise DocumentError('Legacy DOC requires operator-configured Antiword; alternatively save as DOCX or text PDF.')
    if raw[:8]!=bytes.fromhex('d0cf11e0a1b11ae1'):raise DocumentError('Legacy DOC signature mismatch.')
    with tempfile.TemporaryDirectory(prefix='pemzi-doc-') as d:
        p=Path(d)/'source.doc';p.write_bytes(raw)
        r=subprocess.run([path,'-m','UTF-8.txt','-w','0',str(p)],capture_output=True,timeout=12,check=False)
        if r.returncode or len(r.stdout)>MAX_EVIDENCE:raise DocumentError('Legacy DOC extraction failed or exceeds limits; convert to DOCX.')
        lines(e,r.stdout.decode('utf-8',errors='strict'),'legacy DOC','Legacy DOC',layout=True)
    e.warnings.append('Legacy DOC is text-only, without reliable table/page structure. Antiword is an optional external parser; operator must approve its security and installation.')

def unique_json(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise DocumentError('Duplicate JSON keys.')
        d[k]=v
    return d

def extract(raw,ext):
    if type(raw) is not bytes or not 1<=len(raw)<=MAX_FILE or ext not in FORMATS:raise DocumentError('Unsupported format or document size (maximum 4 MiB).')
    e=Evidence()
    if ext in ('.docx','.pptx','.xlsx'):
        pkg=Package(raw,ext)
        try:
            if ext=='.docx':word(e,pkg)
            elif ext=='.pptx':slides(e,pkg)
            else:workbook(e,raw)
            e.warnings.extend(dict.fromkeys(pkg.warnings))
        finally:pkg.z.close()
    elif ext=='.pdf':
        from pypdf import PdfReader
        if not raw.startswith(b'%PDF-'):raise DocumentError('PDF signature mismatch.')
        r=PdfReader(io.BytesIO(raw),strict=True)
        if r.is_encrypted or len(r.pages)>MAX_PAGES:raise DocumentError('Encrypted PDF or more than 50 pages.')
        for i,p in enumerate(r.pages,1):
            text=(p.extract_text(extraction_mode='layout') or '') if '/Contents' in p else ''
            if not text.strip():e.warnings.append(f'PDF page {i} has no extractable text; OCR/manual conversion required.')
            lines(e,text,f'PDF page {i}',f'PDF page {i}',layout=True)
        e.warnings.append('PDF text positions are heuristic. Verify row/column alignment against the original. No OCR, images or chart interpretation.')
    elif ext=='.doc':legacy_doc(e,raw)
    else:
        text=raw.decode('utf-8-sig',errors='strict')
        if '\x00' in text:raise DocumentError('Binary content in text file.')
        if ext in ('.csv','.tsv'):
            for i,row in enumerate(csv.reader(io.StringIO(text),delimiter=',' if ext=='.csv' else '\t',strict=True),1):e.add('delimited table',f'Line {i}',row)
        elif ext=='.json':
            data=json.loads(text,object_pairs_hook=unique_json,parse_float=Decimal,parse_constant=lambda x:(_ for _ in ()).throw(DocumentError('Nonfinite JSON number.')))
            if not isinstance(data,list) or not data or any(not isinstance(r,dict) or set(r)!=set(COLS) or any(type(v) not in (str,int,Decimal) for v in r.values()) for r in data):raise DocumentError('JSON must be a list of records with the five canonical fields.')
            e.add('JSON records','JSON field names',COLS)
            for i,r in enumerate(data,1):e.add('JSON records',f'JSON record {i}',[r[k] for k in COLS])
        else:lines(e,text,'text','Text',layout=True)
    if not e.rows:raise DocumentError('No extractable text or tables. Use a searchable PDF, DOCX or verified transcription.')
    return {'evidence':e.rows,'warnings':e.warnings,'format':ext,'source_sha256':hashlib.sha256(raw).hexdigest()}

def suggest(doc,unit):
    """Only one complete, unambiguous table can be proposed. Never combine sheets or infer missing amounts."""
    if unit not in UNITS:raise DocumentError('Select the source unit explicitly.')
    groups={}
    for r in doc['evidence']:groups.setdefault(r['group'],[]).append(r)
    candidates=[]; recognized=0; errors=[]
    for records in groups.values():
        for ix,head in enumerate(records):
            cells=head['cells']; mapped=[key(x) for x in cells]
            if len(mapped)==5 and set(mapped)==set(COLS):
                recognized+=1
                try:
                    rows=[]; refs={}
                    for row in records[ix+1:]:
                        c=row['cells']
                        if len(c)!=5:raise DocumentError('Inconsistent row width or trailing notes.')
                        d=dict(zip(mapped,c)); period=d['period']
                        if not MONTH.fullmatch(period) or period in refs:raise DocumentError('Invalid, duplicate or total period.')
                        rows.append({'period':period,**{k:amount(d[k],unit) for k in COLS[1:]}});refs[period]=[head['id'],row['id']]
                    normalized=parse_csv(csv_text(rows));candidates.append((normalized,refs))
                except ValueError as x:errors.append(str(x))
            elif len(cells)>=2 and cells[0].casefold().replace('_',' ') in ('metric','line item','financial metric') and all(MONTH.fullmatch(x) for x in cells[1:]):
                recognized+=1
                try:
                    months=cells[1:]; fieldrows={}
                    if len(set(months))!=len(months):raise DocumentError('Duplicate period headings.')
                    for row in records[ix+1:]:
                        c=row['cells']; k=key(c[0]) if c else None
                        if len(c)!=len(cells) or k not in COLS[1:] or k in fieldrows:raise DocumentError('Ambiguous line items; manual mapping required.')
                        fieldrows[k]=row
                    if set(fieldrows)!=set(COLS[1:]):raise DocumentError('Missing actual or budget line items.')
                    rows=[{'period':m,**{k:amount(fieldrows[k]['cells'][j+1],unit) for k in COLS[1:]}} for j,m in enumerate(months)]
                    refs={m:[head['id']]+[fieldrows[k]['id'] for k in COLS[1:]] for m in months}
                    candidates.append((parse_csv(csv_text(rows)),refs))
                except ValueError as x:errors.append(str(x))
    if recognized==1 and len(candidates)==1:
        rows,refs=candidates[0]
        return csv_text(rows),'\n'.join(p+'|'+','.join(refs[p]) for p in sorted(refs)), 'One structured table proposed. Verify every figure, unit and period.'
    return ','.join(COLS)+'\n','', 'Manual mapping required: no unique complete table. '+('; '.join(dict.fromkeys(errors))[:500] if errors else 'Select the correct source evidence; do not infer missing fields.')

def parse_isolated(raw,ext):
    if type(raw) is not bytes or not 1<=len(raw)<=MAX_FILE or ext not in FORMATS:raise DocumentError('Unsupported format or document size.')
    if not SLOTS.acquire(blocking=False):raise DocumentError('Another document is being extracted. Retry later.')
    try:
        # No key path, AI credentials or inherited Python search overrides in child.
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(('PEMZI_','OPENAI_','OLLAMA_','PYTHONPATH','PYTHONHOME'))}
        if ext=='.doc' and os.environ.get('PEMZI_ANTIWORD_EXE'):env['PEMZI_ANTIWORD_EXE']=os.environ['PEMZI_ANTIWORD_EXE']
        env['PYTHONNOUSERSITE']='1'
        try:r=subprocess.run([sys.executable,'-m','pemzi_commercial.document_worker',ext],input=raw,capture_output=True,timeout=35,env=env,cwd=str(Path(__file__).resolve().parents[1]))
        except subprocess.TimeoutExpired as ex:raise DocumentError('Document extraction timed out; split or convert it.') from ex
        if r.returncode or len(r.stdout)>MAX_PROOF:raise DocumentError('Document could not be extracted safely. Verify format, encryption and limits.')
        result=json.loads(r.stdout)
        if 'error' in result:raise DocumentError(result['error'])
        if result.get('source_sha256')!=hashlib.sha256(raw).hexdigest():raise DocumentError('Extraction fingerprint mismatch.')
        return result
    finally:SLOTS.release()

def combine_documents(files,unit):
    """All-or-nothing extraction, single reporting unit and entity scope. Never sum overlapping periods."""
    if unit not in UNITS:raise DocumentError('Select source units explicitly.')
    if not isinstance(files,list) or not 1<=len(files)<=MAX_FILES:raise DocumentError('Select 1–5 financial documents.')
    if any(not isinstance(raw,bytes) or not 1<=len(raw)<=MAX_FILE or ext not in FORMATS for raw,ext in files):raise DocumentError('Unsupported format or document size (4 MiB per file).')
    if sum(len(raw) for raw,ext in files)>MAX_BATCH:raise DocumentError('Combined upload exceeds 16 MiB.')
    if len({hashlib.sha256(raw).hexdigest() for raw,ext in files})!=len(files):raise DocumentError('Identical document supplied more than once; remove duplicate file.')
    if len(files)==1:return parse_isolated(*files[0])
    evidence=[];sources=[];warnings=[];allrows=[];refs={};overlap=False;manual=False
    for ix,(raw,ext) in enumerate(files,1):
        label=f'Document {ix}'
        try:d=parse_isolated(raw,ext)
        except DocumentError as exc:raise DocumentError(label+' ('+ext+'): '+str(exc)) from exc
        sources.append({'id':f'D{ix:02d}','format':ext,'source_sha256':d['source_sha256']})
        translation={}
        for r in d['evidence']:
            eid=f'E{len(evidence)+1:04d}';translation[r['id']]=eid
            evidence.append({**r,'id':eid,'source_id':f'D{ix:02d}','group':label+' / '+r['group'],'locator':label+' / '+r['locator']})
        warnings.extend(label+': '+w for w in d['warnings'])
        text,localrefs,_=suggest(d,unit)
        if not localrefs:manual=True;continue
        for r in parse_csv(text):
            if r['period'] in refs:overlap=True
            allrows.append(r)
        for line in localrefs.splitlines():
            month,ids=line.split('|');refs[month]=[translation[x] for x in ids.split(',')]
    if len(evidence)>MAX_ROWS or len(json.dumps(evidence,ensure_ascii=False).encode())>MAX_EVIDENCE:raise DocumentError('Combined evidence exceeds review limit. Upload fewer/smaller documents.')
    manifest=json.dumps(sources,sort_keys=True,separators=(',',':')).encode()
    d={'format':'batch','source_sha256':hashlib.sha256(manifest).hexdigest(),'sources':sources,'evidence':evidence,'warnings':warnings}
    if overlap or manual or len(allrows)>120:
        d['batch_proposed']=','.join(COLS)+'\n';d['batch_refs']=''
        d['batch_message']='Manual reconciliation required: '+('overlapping periods detected; never add duplicate months automatically.' if overlap else 'one or more files lack a unique complete table, or the month limit is exceeded.')+' Use the source evidence to prepare one row per period.'
    else:
        d['batch_proposed']=csv_text(parse_csv(csv_text(allrows)));d['batch_refs']='\n'.join(m+'|'+','.join(refs[m]) for m in sorted(refs));d['batch_message']='Non-overlapping monthly tables combined. Verify same entity, reporting scope and units for every file.'
    return d

def _cipher(g):return AESGCM(hmac.new(g.mac,b'PEMZI-DOCUMENT-PREVIEW-v1',hashlib.sha256).digest())
def _aad(session):return b'PEMZI-DOCUMENT-v1:'+hashlib.sha256(session.encode()).digest()
def issue(g,session,doc,unit):
    if doc['format']=='batch':
        doc=dict(doc);proposed=doc.pop('batch_proposed');refs=doc.pop('batch_refs');message=doc.pop('batch_message')
    else:proposed,refs,message=suggest(doc,unit)
    payload={'document':doc,'unit':unit,'proposed':proposed,'references':refs,'message':message,'expires':g.clock()+900}
    nonce=os.urandom(12); raw=json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode()
    proof=base64.urlsafe_b64encode(nonce+_cipher(g).encrypt(nonce,raw,_aad(session))).decode()
    if len(proof)>MAX_PROOF:raise DocumentError('Preview exceeds form limit; split document.')
    return payload,proof

def reconcile(g,session,proof,text,refs,note):
    from pemzi_security.core import Denied
    if not isinstance(proof,str) or not 1<=len(proof)<=MAX_PROOF:raise Denied('Invalid document preview.')
    try:
        raw=base64.b64decode(proof,altchars=b'-_',validate=True); p=json.loads(_cipher(g).decrypt(raw[:12],raw[12:],_aad(session)))
        if p['expires']<=g.clock():raise ValueError('Expired')
    except Exception as ex:raise Denied('Invalid, expired or cross-session document preview.') from ex
    rows=parse_csv(text)
    if not isinstance(note,str) or not 10<=len(note.strip())<=1000:raise DocumentError('Enter a reconciliation note (10–1000 characters).')
    if not isinstance(refs,str) or len(refs)>20000:raise DocumentError('Invalid evidence references.')
    known={r['id'] for r in p['document']['evidence']}; mapping={}
    for line in refs.splitlines():
        if not line.strip():continue
        parts=line.strip().split('|')
        if len(parts)!=2:raise DocumentError('Use YYYY-MM|E0001,E0002 evidence format.')
        m,values=parts; ids=[x.strip() for x in values.split(',')]
        if m in mapping or not ids or not set(ids)<=known or len(ids)>20:raise DocumentError('Unknown, duplicate or excessive evidence references.')
        mapping[m]=list(dict.fromkeys(ids))
    if set(mapping)!={r['period'] for r in rows}:raise DocumentError('Every submitted period must have evidence references.')
    d=p['document']; provenance={**d,'source_unit':p['unit'],'normalized_unit':'NGN millions','mapping':mapping,'reconciliation_note':note.strip(),'proposed_csv':p['proposed'],'edited':csv_text(rows)!=p['proposed'],'reviewed_at':g.clock()}
    return rows,provenance
