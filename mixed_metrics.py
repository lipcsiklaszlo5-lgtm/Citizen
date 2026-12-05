"""Conservative, explicit-schema document adapter. No OCR or inferred monetary meaning."""
import csv, io, re, hashlib, zipfile, unicodedata, json
from pathlib import Path
from tempfile import TemporaryDirectory
from decimal import Decimal
from citizen import digest, canonical, Rejected
from analyst import DataEngineer, UNITS, require, month

FIELDS={'org','period','metric','unit','value'}
def norm(x):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD',str(x).casefold()) if not unicodedata.combining(c)).split())
ALIASES={norm(v):k for k,vs in {'org':['org','intézményazonosító'],'period':['period','hónap'],'metric':['metric','mutató'],'unit':['unit','mértékegység'],'value':['value','érték']}.items() for v in vs}
METRICS={norm(x):x for x in UNITS}|{norm(k):v for k,v in {'Energiaköltség':'energy_cost','Karbantartási költség':'maintenance_cost','Működési keret':'operating_budget','Működési költség':'operating_cost','Kintlévőség':'receivables','Hulladékügyek':'waste_cases','Előírt őrzési idő':'security_required','Igazolt őrzési idő':'security_verified'}.items()}
UNIT_ALIASES={'huf':'HUF','ft':'HUF','count':'count','db':'count','minute':'minute','perc':'minute'}

def table_rows(rows,prefix):
    header=None
    for i,rr in enumerate(rows,1):
        r=list(rr); r=['' if x is None else str(x) for x in r]
        if not any(x.strip() for x in r):continue
        keys=[ALIASES.get(norm(x)) for x in r]
        if len(keys)==5 and set(keys)==FIELDS:
            if header is not None:raise ValueError('repeated table header')
            header=keys;continue
        if header is None:raise ValueError('unsupported header')
        if len(r)!=5:raise ValueError('malformed row')
        yield dict(zip(header,r)),i,f'{prefix}:row{i}'
    if header is None:raise ValueError('missing header')

def labeled(lines,prefix):
    b={};start=0
    for i,line in enumerate([*lines,'---'],1):
        line=line.strip()
        if line=='---':
            if not b:continue
            if set(b)!=FIELDS:raise ValueError('incomplete labeled record')
            yield b,start,f'{prefix}:lines{start}-{i-1}';b={};continue
        if not line:continue
        if ':' not in line:raise ValueError('unexpected text in labeled record')
        key,val=line.split(':',1);key=ALIASES.get(norm(key))
        if key is None or key in b:raise ValueError('unknown or duplicate label')
        if not b:start=i
        b[key]=val.strip()
    if not start:raise ValueError('no labeled record')

def archive_guard(raw,suffix):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist()
        if len(infos)>500 or sum(x.file_size for x in infos)>16_000_000:raise ValueError('expanded archive limit')
        if suffix=='.xlsx':
            import xml.etree.ElementTree as ET
            for x in infos:
                if x.filename.startswith('xl/') and x.filename.endswith('.xml'):
                    root=ET.fromstring(z.read(x));ns='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
                    if any(c.tag==ns+'f' for c in root.iter()):raise ValueError('formula cells require exported values')
                    if sum(c.tag==ns+'c' for c in root.iter())>10000:raise ValueError('cell limit')

def extract(raw,suffix,org,period):
    out=[];issues=[]
    def consume(gen):
        for row,i,loc in gen:
            try:
                require(row['org']==org and row['period']==period,'scope or period mismatch')
                metric=METRICS.get(norm(row['metric']));unit=UNIT_ALIASES.get(norm(row['unit']))
                require(metric in UNITS and unit==UNITS[metric],'metric or unit mismatch')
                v=row['value'].strip()
                # Explicit integer or Hungarian space-separated integer; no inferred decimal locale.
                require(re.fullmatch(r'(?:[0-9]{1,15}|[0-9]{1,3}(?:[ \u00a0\u202f][0-9]{3}){1,4})',v),'nonnegative integer required')
                out.append({'metric':metric,'unit':unit,'value':int(re.sub(r'\s','',v)),'row':i,'locator':loc})
                require(len(out)<=2000,'row limit')
            except Rejected as e:issues.append({'row':i,'locator':loc,'reason':str(e)})
    try:
        if suffix=='.csv':
            text=raw.decode('utf-8-sig'); dialect=csv.Sniffer().sniff(text.splitlines()[0],delimiters=',;\t');consume(table_rows(csv.reader(io.StringIO(text),dialect,strict=True),'csv'))
        elif suffix=='.xlsx':
            archive_guard(raw,suffix)
            from artifact_tool import Blob,SpreadsheetFile
            with TemporaryDirectory() as d:
                p=Path(d)/'input.xlsx';p.write_bytes(raw);wb=SpreadsheetFile.import_xlsx(Blob.load(str(p)))
                for sh in wb.worksheets.items:
                    consume(table_rows(sh.get_used_range().values,'xlsx/'+sh.name))
        elif suffix=='.docx':
            archive_guard(raw,suffix)
            from docx import Document
            doc=Document(io.BytesIO(raw))
            if any(p.text.strip() for p in doc.paragraphs) and doc.tables:raise ValueError('mixed text/table layout needs review')
            if doc.tables:
                for i,t in enumerate(doc.tables,1):consume(table_rows(([c.text for c in r.cells] for r in t.rows),f'docx/table{i}'))
            else:consume(labeled([p.text for p in doc.paragraphs],'docx'))
        elif suffix=='.pdf':
            import fitz
            with fitz.open(stream=raw,filetype='pdf') as doc:
                if doc.needs_pass or len(doc)>50:raise ValueError('encrypted or oversized PDF')
                for i,p in enumerate(doc,1):
                    if p.get_images(full=True):raise ValueError('image-bearing PDF requires separate review; OCR not enabled')
                    consume(labeled(p.get_text(sort=True).splitlines(),f'pdf/page{i}'))
        else:raise ValueError('unsupported file type')
    except Exception as e:
        issues.append({'row':0,'locator':suffix,'reason':str(e)[:200] or type(e).__name__})
    if not out:issues.append({'row':0,'locator':suffix,'reason':'no usable records'})
    if issues:out=[] # atomic quarantine, do not release partial rows
    return out,issues

def ingest_document(data,org,actor,period,raw,suffix,now):
    data.u._role(org,actor,{'coordinator'});data.u._time(now);month(period)
    require(isinstance(raw,bytes) and len(raw)<=2_000_000,'file limit')
    require(suffix in {'.csv','.xlsx','.docx','.pdf'},'unsupported suffix')
    sha=hashlib.sha256(raw).hexdigest();rows,issues=extract(raw,suffix,org,period)
    body={'source_sha256':sha,'period':period,'rows':rows,'issues':issues,'adapter':'mixed-metrics-v1'+suffix,'assertion_status':'unverified_import'}
    bid=digest([org,period,sha,body['adapter']]);h=digest(body)
    with data.db:
        data.db.execute('BEGIN IMMEDIATE')
        old=data.db.execute('SELECT hash FROM analyst_batches WHERE org=? AND id=?',(org,bid)).fetchone()
        if old:require(old[0]==h,'batch integrity');return bid
        from corrections import archive,reject_retired_source
        reject_retired_source(data,org,period,sha)
        data.db.execute('INSERT INTO analyst_batches VALUES(?,?,?,?,?,?)',(org,bid,period,canonical(body),h,now))
        archive(data,org,bid,raw)
        data.k._append(org,'analyst:batch:'+bid,{'kind':'data_staging','hash':h,'actor':actor,'at':now})
    return bid
