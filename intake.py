"""Read-only mixed-format reconciliation, without an LLM. Not payment approval."""
import csv, hashlib, re, unicodedata, io
from pathlib import Path
from collections import defaultdict, Counter
from decimal import Decimal
from docx import Document
import fitz
from artifact_tool import Blob, SpreadsheetFile

def norm(s):
 return ' '.join(''.join(c for c in unicodedata.normalize('NFKD',str(s).casefold()) if not unicodedata.combining(c)).split())
ALIASES={'ref':['ügyazonosító','ügyszám','hivatkozás','ügyiratszám'],'role':['típus','bizonylat','iratfajta'],'amount':['összeg','nettó érték','nettó összeg','érték (ft)'],'site':['helyszín','telephely','létesítmény']}
HEADERS={norm(v):k for k,vs in ALIASES.items() for v in vs}
ROLES={'igeny':'request','megrendeles':'order','teljesites':'completion','szamla':'invoice'}
REQUIRED=set(ALIASES)
def record(row,source,sha):
 if set(row)!=REQUIRED: raise ValueError('incomplete schema')
 r=ROLES.get(norm(row['role'])); key=re.sub(r'\s+','',str(row['ref'])).upper().replace('–','-')
 if not re.fullmatch(r'[A-Z]{2}-[0-9]{6}',key): raise ValueError('missing or invalid reference')
 if not r: raise ValueError('unknown document type')
 site=norm(row['site']); s=re.sub(r'\s+','',str(row['amount'])); s=re.sub(r'(?i)(HUF|Ft)$','',s).replace(',','.')
 if not site or not re.fullmatch(r'[0-9]+(?:\.[0-9]{1,2})?',s): raise ValueError('unsupported value')
 n=Decimal(s)
 if n<=0 or n!=n.to_integral_value(): raise ValueError('unsupported noninteger HUF')
 return dict(ref=key,role=r,amount=int(n),site=site,source=source,sha256=sha)
def tabular(rows,prefix):
 header=None
 for i,row in enumerate(rows,1):
  row=['' if v is None else str(v) for v in row]
  if not any(x.strip() for x in row): continue
  keys=[HEADERS.get(norm(v)) for v in row]
  if set(k for k in keys if k)==REQUIRED and len([k for k in keys if k])==len(REQUIRED): header=keys; continue
  if header: yield {k:row[j] if j<len(row) else '' for j,k in enumerate(header) if k},f'{prefix}:{i}'
 if header is None: raise ValueError('unsupported table schema')
def labeled(lines,prefix):
 block={}; start=0
 for i,line in enumerate([*lines,'---'],1):
  line=line.strip()
  if not line or line=='---':
   if block: yield block,f'{prefix}:{start}-{i-1}'
   block={}; continue
  if ':' not in line: continue
  k,v=line.split(':',1); key=HEADERS.get(norm(k))
  if key:
   if key in block: raise ValueError('duplicate label')
   if not block: start=i
   block[key]=v.strip()
 if not start: raise ValueError('unsupported text schema')
def extract(path):
 sha=hashlib.sha256(path.read_bytes()).hexdigest(); found=[]; issues=[]
 def consume(gen):
  try:
   for row,loc in gen:
    try: found.append(record(row,loc,sha))
    except ValueError as e: issues.append(dict(source=loc,reason=str(e)))
  except ValueError as e: issues.append(dict(source=path.name,reason=str(e)))
 try:
  if path.suffix=='.csv':
   raw=path.read_bytes()
   try: txt=raw.decode('utf-8-sig')
   except UnicodeDecodeError: txt=raw.decode('cp1250')
   dialect=csv.Sniffer().sniff(txt[:4096],delimiters=',;\t'); consume(tabular(csv.reader(io.StringIO(txt),dialect),path.name))
  elif path.suffix=='.xlsx':
   wb=SpreadsheetFile.import_xlsx(Blob.load(str(path)))
   for sh in wb.worksheets.items: consume(tabular(sh.get_used_range().values,f'{path.name}/{sh.name}'))
  elif path.suffix=='.docx':
   doc=Document(path)
   for i,table in enumerate(doc.tables,1): consume(tabular(([c.text for c in r.cells] for r in table.rows),f'{path.name}/table{i}'))
   if not doc.tables: consume(labeled([p.text for p in doc.paragraphs],path.name))
  elif path.suffix=='.pdf':
   with fitz.open(path) as doc:
    for i,page in enumerate(doc,1): consume(labeled(page.get_text(sort=True).splitlines(),f'{path.name}/p{i}'))
  else: raise ValueError('unsupported file')
 except Exception as e: issues.append(dict(source=path.name,reason=type(e).__name__+': '+str(e)))
 return found,issues

def reconcile(records):
 groups=defaultdict(list)
 for r in records: groups[r['ref']].append(r)
 out={}
 for key,rs in sorted(groups.items()):
  by=defaultdict(set)
  for r in rs: by[r['role']].add((r['amount'],r['site']))
  missing=sorted(set(ROLES.values())-by.keys()); conflict=len(set().union(*by.values()))>1
  status='conflict' if conflict else 'missing' if missing else 'consistent'
  out[key]=dict(status=status,missing=missing,source_count=len(rs),duplicates=len(rs)-sum(map(len,by.values())),evidence=rs)
 return out

def intake(folder):
 records=[]; issues=[]; files=[]
 for p in sorted(Path(folder).iterdir()):
  if not p.is_file(): continue
  rs,errs=extract(p); records.extend(rs); issues.extend(errs); files.append(dict(file=p.name,records=len(rs),issues=len(errs)))
 cases=reconcile(records); candidates=Counter()
 for case in cases.values():
  if case['status']!='consistent': continue
  for role in {r['role'] for r in case['evidence']}-{'request'}: candidates[role]+=1
 return dict(files=files,records=len(records),issues=issues,cases=cases,draft_candidates=[dict(source='request',target=k,fields=['amount','site'],observations=v,requires_review=True) for k,v in sorted(candidates.items())],auto_approved=0)

if __name__=='__main__':
 import sys,json
 print(json.dumps(intake(sys.argv[1]),ensure_ascii=False,indent=2))
