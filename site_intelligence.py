"""Explicit site-scoped evidence; no allocation of institution totals or automatic savings claims."""
import csv, io, re, json, hashlib
from collections import defaultdict
from analyst import month, prior, require
from citizen import Rejected, canonical, digest
from outcome import cost_bridge

UNITS={'operating_cost':'HUF','energy_cost':'HUF','maintenance_cost':'HUF','revenue':'HUF','operating_budget':'HUF','security_required':'minute','security_verified':'minute','visits':'count'}
COLS={'org','site','period','metric','unit','value'}
ALIASES={'bath':('sárkányfürdőt','sárkányfürdő','sárkány wellness és gyógyfürdő'), 'camp':('kempinget','kemping','sárkány apartman és kemping'), 'incubator':('inkubátorházat','inkubátorház'), 'market':('városi piacot','városi piac')}

def demo_sites():
 from nyirbator_reference import load
 return { (f['operator'],f['id']):f['name'] for f in load()['facilities'] if f['operator'] in {'tourism','maintenance'} }

class SiteIntelligence:
 def __init__(self,w,sites=None):
  self.w=w;self.u=w.u;self.db=w.db;self.k=w.k;self.sites=dict(sites or {})
  self.db.execute('CREATE TABLE IF NOT EXISTS site_sources(org TEXT, site TEXT, id TEXT, period TEXT, raw BLOB, body TEXT, hash TEXT, PRIMARY KEY(org,site,id))')
 def scope(self,org,actor,site,write=False):
  self.u._role(org,actor,{'coordinator'} if write else {'coordinator','reviewer','director'})
  require((org,site) in self.sites,'site scope denied')
 def parse(self,org,text,context):
  t=text.strip().casefold().rstrip('.!?')
  if context and context.get('intent')=='site_analysis':
   site=context['site'];p=context['period']
   if t in {'elemezd újra','frissítsd az elemzést'}:return {'intent':'site_analysis','period':p,'site':site}
   if t in {'az előző hónapot is','és az előző hónapot','most az előző hónapot'}:return {'intent':'site_analysis','period':prior(p),'site':site}
   m=re.fullmatch(r'(?:és |most )?(\d{4}-\d{2})(?:-t)?(?: is)?',t)
   if m:month(m[1]);return {'intent':'site_analysis','period':m[1],'site':site}
  m=re.fullmatch(r'(\d{4}-\d{2}):\s*(.+)',t)
  if not m:return None
  p,body=m.groups()
  for site,aliases in ALIASES.items():
   for name in aliases:
    if body in (f'elemezd a(z) {name}',f'elemezd a {name}',f'elemezd az {name}',f'vizsgáld meg a {name} kiadásait',f'vizsgáld meg az {name} kiadásait',f'derítsd ki, hogyan lehetne gazdaságosabban működtetni a {name}',f'hogyan lehetne gazdaságosabban működtetni a {name}',f'hogyan lehetne gazdaságosabban működtetni a {name} anélkül, hogy romlana a szolgáltatások színvonala'):
     month(p)
     if (org,site) not in self.sites:return None
     return {'intent':'site_analysis','period':p,'site':site}
  return None
 def prepare(self,org,actor,site,period,raw,now,*,multi=False):
  self.scope(org,actor,site,True);self.u._time(now);month(period)
  require(isinstance(raw,bytes) and 0<len(raw)<=2_000_000,'site file limit')
  rows=[]
  try:
   text=raw.decode('utf-8-sig');dialect=csv.Sniffer().sniff(text.splitlines()[0],delimiters=',;\t');reader=csv.DictReader(io.StringIO(text),dialect=dialect,strict=True)
   require(reader.fieldnames and len(reader.fieldnames)==len(COLS) and set(reader.fieldnames)==COLS,'site CSV schema')
   for i,r in enumerate(reader,2):
    require(i<=10001 and set(r)==COLS and all(isinstance(v,str) for v in r.values()),'site row invalid')
    require(r['org']==org and r['period']==period,'site/period mismatch')
    if multi:require((org,r['site']) in self.sites,'site scope denied')
    else:require(r['site']==site,'site/period mismatch')
    metric=r['metric'];require(metric in UNITS and r['unit']==UNITS[metric],'site metric/unit mismatch')
    require(re.fullmatch(r'[0-9]{1,15}',r['value'].strip()),'site integer required')
    if not multi or r['site']==site:rows.append({'metric':metric,'unit':r['unit'],'value':int(r['value']),'row':i})
  except (UnicodeError,csv.Error,ValueError,IndexError) as e:raise Rejected('unreadable site CSV') from e
  require(rows,'empty site CSV')
  b={'org':org,'site':site,'period':period,'sha256':hashlib.sha256(raw).hexdigest(),'rows':rows,'status':'unverified_import'}
  return digest(b),b,raw
 def ingest_many(self,org,actor,site,files,now):
  prepared=[self.prepare(org,actor,site,p,raw,now) for p,raw in files]
  return self._commit(org,actor,prepared,now)
 def ingest_portfolio(self,org,actor,files,now):
  # One existing source, original bytes and row positions retained for each site.
  # Validate every row and all files before any write. No inferred scope or units.
  self.u._role(org,actor,{'coordinator'});self.u._time(now);prepared=[]
  require(0<len(files)<=8,'portfolio attachments required')
  for period,raw in files:
   month(period);require(isinstance(raw,bytes) and 0<len(raw)<=2_000_000,'site file limit')
   try:
    text=raw.decode('utf-8-sig');reader=csv.DictReader(io.StringIO(text),dialect=csv.Sniffer().sniff(text.splitlines()[0],delimiters=',;\t'),strict=True)
    require(reader.fieldnames and len(reader.fieldnames)==len(COLS) and set(reader.fieldnames)==COLS,'site CSV schema')
    found=set()
    for i,r in enumerate(reader,2):
     require(i<=10001 and set(r)==COLS and all(isinstance(v,str) for v in r.values()),'site row invalid')
     require(r['org']==org and r['period']==period and (org,r['site']) in self.sites,'site/period mismatch')
     found.add(r['site'])
    require(found,'empty site CSV')
   except (UnicodeError,csv.Error,ValueError,IndexError) as e:raise Rejected('unreadable portfolio CSV') from e
   for site in sorted(found):prepared.append(self.prepare(org,actor,site,period,raw,now,multi=True))
  ids=self._commit(org,actor,prepared,now)
  return [{'site':b['site'],'period':b['period'],'sha256':b['sha256'],'batch':bid,'rows':len(b['rows'])} for bid,(_,b,_) in zip(ids,prepared)]
 def _commit(self,org,actor,prepared,now):
  out=[]
  with self.db:
   self.db.execute('BEGIN IMMEDIATE')
   for bid,b,raw in prepared:
    site=b['site']
    old=self.db.execute('SELECT body,raw,hash,period FROM site_sources WHERE org=? AND site=? AND id=?',(org,site,bid)).fetchone()
    event=self.db.execute('SELECT body FROM events WHERE org=? AND request=?',(org,'site:source:'+bid)).fetchone()
    if old or event:
     require(old and event and old['body']==canonical(b) and old['raw']==raw and old['hash']==bid and old['period']==b['period'] and json.loads(event[0])['hash']==bid,'site source integrity')
    else:
     self.db.execute('INSERT INTO site_sources VALUES(?,?,?,?,?,?,?)',(org,site,bid,b['period'],raw,canonical(b),bid));self.k._append(org,'site:source:'+bid,{'kind':'site_source','hash':bid,'site':site,'period':b['period'],'at':now,'actor':actor})
    out.append(bid)
  return out
 def snapshot(self,org,actor,site,period,now):
  self.scope(org,actor,site);self.u._time(now);month(period)
  values=defaultdict(lambda:defaultdict(list));batches=[]
  events={}
  for e in self.db.execute("SELECT request,body FROM events WHERE org=? AND request LIKE 'site:source:%'",(org,)):
   b=json.loads(e['body']);require(e['request']=='site:source:'+b['hash'] and b['kind']=='site_source','site event integrity')
   if b['site']==site and b['period']==period:events[b['hash']]=b
  rows=self.db.execute('SELECT * FROM site_sources WHERE org=? AND site=? AND period=?',(org,site,period)).fetchall()
  require(set(events)=={r['id'] for r in rows},'site source audit binding')
  for r in sorted(rows,key=lambda r:r['id']):
   b=json.loads(r['body']);h=digest(b);require(h==r['id']==r['hash'] and (b['org'],b['site'],b['period'])==(org,site,period) and isinstance(r['raw'],bytes) and hashlib.sha256(r['raw']).hexdigest()==b['sha256'],'site source integrity')
   if events[h]['at']>now:continue
   batches.append(h)
   for x in b['rows']:values[x['metric']][x['value']].append({'sha256':b['sha256'],'batch':h,'row':x['row']})
  facts={};conflicts={}
  for m,v in sorted(values.items()):
   if len(v)>1:conflicts[m]=[{'value':n,'sources':s} for n,s in sorted(v.items())]
   else:
    n,s=next(iter(v.items()));facts[m]={'value':n,'unit':UNITS[m],'sources':s,'status':'unverified_import'}
  return {'org':org,'site':site,'period':period,'facts':facts,'conflicts':conflicts,'issues':[],'missing':sorted(set(UNITS)-set(facts)),'batches':batches}
 def report(self,org,actor,site,period,now):
  cur=self.snapshot(org,actor,site,period,now);prev=self.snapshot(org,actor,site,prior(period),now);facts=cur['facts'];gaps=[]
  for name,s in [('current',cur),('previous',prev)]:
   gaps.extend(name+':'+m for m in s['missing'])
   if s['conflicts']:gaps.append(name+':conflicts')
  bridge=cost_bridge(cur,prev);gaps+=['measured_service_quality','verified_allocation_and_contract_terms','causal_evidence']
  if bridge is None:gaps.append('comparable_cost_breakdown')
  def difference(a,b):return facts[a]['value']-facts[b]['value'] if a in facts and b in facts else None
  # No aggregate fallback; a site-tagged open job is only context, not proof of cause.
  jobs=[]
  for j in self.u.inbox(org,actor):
   if j['state'] in ('closed','withdrawn'):continue
   detail=self.u.detail(org,actor,j['id'])
   if detail['site']==site:jobs.append({**j,'site':site,'origin':detail['origin']})
  return {'site':site,'name':self.sites[(org,site)],'period':period,'current':cur,'previous':prev,'cost_bridge':bridge,'operating_balance_huf':difference('revenue','operating_cost'),'budget_gap_huf':difference('operating_cost','operating_budget'),'guard_gap_minutes':difference('security_required','security_verified'),'open_jobs':jobs,'open_jobs_scope':'current_queue_not_historical','evidence_gaps':gaps,'service_quality_proven':False,'action_authorized':False,'savings_proven':False,'scope':'explicit_site_only'}
