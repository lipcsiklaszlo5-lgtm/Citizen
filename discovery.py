"""Conservative, read-only record discovery. No LLM, no shared case IDs.
The registry is approved configuration, not learned semantics. Never authorize payment."""
import csv, io, re, hashlib, json
from datetime import date
from pathlib import Path
from collections import defaultdict, Counter
from intake import norm
from docx import Document
import fitz
from artifact_tool import Blob, SpreadsheetFile

REGISTRY={
 'org':{'turizmus':['Turisztikai igazgatóság'],'varos':['Városüzemeltetési iroda'],'kultura':['Kulturális központ']},
 'site':{'piac':['Városi Piac'],'sport':['Sporttelep'],'raktar':['Központi raktár'],'furdo':['Sárkányfürdő'],'kemping':['Kemping']},
 'work':{'villany':['világítás javítása'],'viz':['csaptelep cseréje'],'zár':['zár javítása'],'festes':['fal festése']},
 'vendor':{'a':['Fiktív Alfa Kft.'],'b':['Fiktív Béta Kft.'],'c':['Fiktív Gamma Kft.']},
 'role':{'request':['igénylés','kezdeményezte'],'order':['megrendelés','megrendelték'],'completion':['teljesítés','elvégezte'],'invoice':['számla','kiszámlázta']}}
LEX={f:{norm(a):v for v,aliases in d.items() for a in aliases} for f,d in REGISTRY.items()}
FIELDS=tuple(LEX)+('date','amount')
ROLE_ORDER=('request','order','completion','invoice')
DATE_RE=r'\b(20\d{2})[-./](\d{2})[-./](\d{2})\b'
MONEY_RE=r'(?<![\w\d])([0-9]{1,3}(?:[\s\u00a0\u202f]+[0-9]{3})+|[0-9]+)\s*(?:Ft|HUF)\b'

def day(s):
 m=re.fullmatch(DATE_RE,str(s).strip())
 if not m:return None
 try:return date(*map(int,m.groups())).isoformat()
 except ValueError:return None

def amount(s):
 if isinstance(s,(int,float)) and not isinstance(s,bool):return int(s) if s>0 and s==int(s) else None
 m=re.fullmatch(MONEY_RE,str(s).strip(),re.I)
 return (int(re.sub(r'\s','',m[1])) or None) if m else None

def classify(v):
 out=[(f,vs[norm(v)]) for f,vs in LEX.items() if norm(v) in vs]
 if day(v):out.append(('date',day(v)))
 if amount(v):out.append(('amount',amount(v)))
 return out

def table(rows,source):
 rows=list(rows); out=[]; issues=[]
 # Infer columns by value distributions, not headers. A field must be unique.
 scores=defaultdict(Counter)
 for row in rows:
  for i,v in enumerate(row):
   for f,_ in classify(v):scores[i][f]+=1
 mapping={}
 for f in FIELDS:
  ranked=sorted(((c[f],i) for i,c in scores.items() if c[f]),reverse=True)
  if not ranked or (len(ranked)>1 and ranked[0][0]==ranked[1][0]):return [],[{'source':source,'reason':'unknown_or_ambiguous_column:'+f}]
  mapping[f]=ranked[0][1]
 if len(set(mapping.values()))!=len(FIELDS):return [],[{'source':source,'reason':'column_collision'}]
 for n,row in enumerate(rows,1):
  vals={f:dict(classify(row[i])).get(f) for f,i in mapping.items() if i<len(row)}
  if not any(v is not None for v in vals.values()):continue
  loc=f'{source}:{n}'
  if len(vals)!=len(FIELDS) or any(v is None for v in vals.values()):issues.append({'source':loc,'reason':'incomplete_record'});continue
  out.append(vals|{'source':loc})
 return out,issues

def narrative(text,source):
 t=norm(text); vals={}
 # Conservative quarantine: negative/conditional wording needs semantic review.
 if re.search(r"\b(nem|sem|elmaradt|meghiusult|felteteles|tervezett|ha|allitolag)\b",t):
  return None,{'source':source,'reason':'uncertain_or_negative_narrative'}
 for f,vs in LEX.items():
  matches={v for a,v in vs.items() if re.search(r'(?<!\w)'+re.escape(a)+r'(?!\w)',t)}
  if len(matches)!=1:return None,{'source':source,'reason':'missing_or_ambiguous_'+f}
  vals[f]=matches.pop()
 ds={day(m[0]) for m in re.finditer(DATE_RE,text)}; ms={amount(m[0]) for m in re.finditer(MONEY_RE,text,re.I)}
 if len(ds)!=1 or None in ds or len(ms)!=1 or None in ms:return None,{'source':source,'reason':'missing_or_ambiguous_date_amount'}
 return vals|{'date':ds.pop(),'amount':ms.pop(),'source':source},None

def extract(path):
 found=[]; issues=[]; sha=hashlib.sha256(path.read_bytes()).hexdigest()
 def tab(rows,source):
  a,b=table(rows,source);found.extend(a);issues.extend(b)
 def para(t,source):
  if not t.strip():return
  a,b=narrative(t,source)
  (found if a else issues).append(a or b)
 try:
  if path.suffix=='.csv':
   raw=path.read_bytes()
   try:t=raw.decode('utf-8-sig')
   except UnicodeDecodeError:t=raw.decode('cp1250')
   tab(csv.reader(io.StringIO(t),csv.Sniffer().sniff(t[:4096],delimiters=',;\t')),path.name)
  elif path.suffix=='.xlsx':
   wb=SpreadsheetFile.import_xlsx(Blob.load(str(path)))
   for s in wb.worksheets.items:tab(s.get_used_range().values,path.name+'/'+s.name)
  elif path.suffix=='.docx':
   d=Document(path)
   for i,p in enumerate(d.paragraphs,1):para(p.text,f'{path.name}/paragraph:{i}')
   for i,t in enumerate(d.tables,1):tab(([c.text for c in r.cells] for r in t.rows),f'{path.name}/table:{i}')
  elif path.suffix=='.pdf':
   with fitz.open(path) as d:
    for i,p in enumerate(d,1):
     txt=p.get_text(sort=True).strip(); loc=f'{path.name}/page:{i}'
     if not txt:issues.append({'source':loc,'reason':'image_only_or_empty_page'});continue
     # Each page is one document record in this prototype.
     para(txt,loc)
  else:raise ValueError('unsupported file')
 except Exception as e:issues.append({'source':path.name,'reason':type(e).__name__+': '+str(e)})
 for r in found:r['sha256']=sha
 return found,issues

def signature(r):return tuple(r[f] for f in ('org','site','work','vendor'))
def days(a,b):return (date.fromisoformat(b['date'])-date.fromisoformat(a['date'])).days

def reconcile(records):
 # Use only identity and time; amounts are independently checked AFTER linking.
 anchors=[r for r in records if r['role']=='request']; others=[r for r in records if r['role']!='request']
 groups={a['source']:[a] for a in anchors}; ambiguity=defaultdict(set); unlinked=[]; candidates=defaultdict(list)
 for b in others:
  aa=[a for a in anchors if signature(a)==signature(b) and 0<=days(a,b)<=14]
  if len(aa)!=1:
   unlinked.append({'record':b,'reason':'ambiguous_anchor' if aa else 'no_anchor'})
   for a in aa:ambiguity[a['source']].add(b['source'])
  else:candidates[(aa[0]['source'],b['role'])].append(b)
 for (key,role),rs in candidates.items():
  if len(rs)>1:
   for r in rs:unlinked.append({'record':r,'reason':'multiple_same_role'});ambiguity[key].add(r['source'])
  else:groups[key].append(rs[0])
 out=[]; sequences=Counter()
 for key,rs in groups.items():
  by={r['role']:r for r in rs}; missing=[r for r in ROLE_ORDER if r not in by]; conflict=len({r['amount'] for r in rs})>1
  dates=[by[r]['date'] for r in ROLE_ORDER if r in by]; chronology=dates==sorted(dates)
  status='ambiguous' if ambiguity[key] else 'conflict' if conflict or not chronology else 'missing' if missing else 'consistent'
  if status=='consistent':sequences[tuple(r['role'] for r in sorted(rs,key=lambda r:r['date']))]+=1
  out.append({'anchor':key,'status':status,'records':rs,'missing':missing,'ambiguous_sources':sorted(ambiguity[key])})
 return {'cases':out,'unlinked':unlinked,'observed_sequences':[{'roles':k,'count':v,'requires_review':True} for k,v in sequences.items()],'auto_approved':0}

def run(folder):
 records=[]; issues=[]
 for p in sorted(Path(folder).iterdir()):
  if p.is_file():
   a,b=extract(p);records.extend(a);issues.extend(b)
 return {'records':records,'issues':issues}|reconcile(records)
if __name__=='__main__':
 import sys
 print(json.dumps(run(sys.argv[1]),ensure_ascii=False,indent=2))
