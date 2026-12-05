"""Citizen Work: persistent delegated tasks, explicit scoped intents, bounded monitoring.
Trusted caller identity, sandbox only. No arbitrary code or LLM-generated authority.
"""
import json,re,hashlib,uuid
from pathlib import PurePath
from citizen import Rejected,canonical,digest
from analyst import require,month,prior
from strategic import StrategicOps

READ={'analysis','inbox','contracts','overview','city_capacity','city_scenario','city_brief','reception','bath_reception','camp_reception'}
PATTERNS={
 'city_brief':r'készíts városvezetői döntési jelentést (\d{4}-\d{2})[.!]?',
 'portfolio_import':r'dolgozd fel a létesítményi adatforrásokat (\d{4}-\d{2})[.!]?',
 'city_scenario':r'(?:szimuláld a városi létesítmények költségvetési változását|vizsgáld meg a létesítmények költségvetési kockázatát) (\d{4}-\d{2})[.!]?',
 'bath_reception':r'(?:ellenőrizd a strand pénztárát|ellenőrizd a strand recepcióját)[.!]?',
 'camp_reception':r'(?:ellenőrizd a kemping pénztárát|ellenőrizd a kemping recepcióját)[.!]?',
 'reception':r'(?:ellenőrizd a portaszolgálatot|mutasd a portaszolgálat állapotát)[.!]?',
 'mission':r'készíts teljes működési jelentést és intézkedési tervet (\d{4}-\d{2})[.!]?',
 'overview':r'készíts működési áttekintést (\d{4}-\d{2})[.!]?',
 'analysis':r'(?:elemezd|vizsgáld át|készíts jelentést erről:) (\d{4}-\d{2})(?: havi adatokat| havi működését)?[.!]?',
 'strategy':r'(?:készíts intézkedési tervet|tervezd meg a költségcsökkentést) (\d{4}-\d{2})[.!]?',
 'inbox':r'(?:mutasd a feladatokat|mutasd a nyitott ügyeket)[.!]?',
 'contracts':r'(?:ellenőrizd a vagyonvédelmi szerződéseket|mutasd a szerződéses eltéréseket)[.!]?'}

def interpret(text):
 require(isinstance(text,str) and 0<len(text.strip())<=2000,'invalid request')
 from city_capacity import ALIASES
 if text.strip().casefold().rstrip('.!?') in ALIASES:return {'intent':'city_capacity','period':None}
 for intent,pattern in PATTERNS.items():
  m=re.fullmatch(pattern,text.strip().casefold())
  if m:
   p=m.group(1) if m.lastindex else None
   if p:month(p)
   return {'intent':intent,'period':p}
 return {'intent':'clarify','period':None}

class Work:
 def __init__(self,u,language_adapter=None,sites=None):
  self.language_adapter=language_adapter;self.u=u;self.k=u.k;self.db=u.db;self.s=StrategicOps(u)
  self.db.executescript('''CREATE TABLE IF NOT EXISTS work_tasks(id TEXT PRIMARY KEY, org TEXT, owner TEXT, body TEXT, hash TEXT);
  CREATE TABLE IF NOT EXISTS work_files(task TEXT, n INTEGER, raw BLOB, PRIMARY KEY(task,n));
  CREATE TABLE IF NOT EXISTS work_results(task TEXT PRIMARY KEY, body TEXT, hash TEXT);
  CREATE TABLE IF NOT EXISTS work_watches(id TEXT PRIMARY KEY, org TEXT, owner TEXT, body TEXT, hash TEXT);
  CREATE TABLE IF NOT EXISTS work_watch_stops(id TEXT PRIMARY KEY, at INTEGER);
  CREATE TABLE IF NOT EXISTS work_watch_runs(watch TEXT, slot INTEGER, task TEXT, PRIMARY KEY(watch,slot));''')
  from event_watch import EventWatches
  self.events=EventWatches(self)
  from mission import Missions
  self.missions=Missions(self)
  from site_intelligence import SiteIntelligence
  self.sites=SiteIntelligence(self,sites)
  from hospitality import Hospitality
  self.hospitality=Hospitality(self)
 def _hospitality_scope(self,org,actor,kind):
  require(getattr(self,'experimental_hospitality',True),'manual hospitality experiment parked; live integration required')
  self.hospitality.scope(org,actor,kind.split('_')[0])
 def _reception_scope(self,org,actor):
  sec=getattr(self.u,'security_ops',None);require(sec is not None,'reception unavailable')
  sites=sorted(sec.access.get((org,actor),()))
  require(len(sites)==1,'explicit single reception site required');sec.reception.scope(org,actor,sites[0]);return sec.reception,sites[0]
 def _role(self,org,actor):
  self.u._role(org,actor,{'coordinator','reviewer','director'})
  guard=getattr(self,'principal_guard',None)
  if guard:guard(org,actor)
 def _event(self,org,key,body):self.k._append(org,'work:'+key,body)
 def _bound(self,org,key,h):
  row=self.db.execute('SELECT body FROM events WHERE org=? AND request=?',(org,'work:'+key)).fetchone()
  require(row is not None and json.loads(row[0]).get('hash')==h,'work audit binding')
 def submit(self,org,actor,text,now,*,request=None,files=(),assumptions=None,parent=None,_scheduled=False):
  self._role(org,actor);self.u._time(now)
  from delegation import resolve,suggest
  require(isinstance(text,str) and 0<len(text.strip())<=2000,'invalid request')
  context=None
  if parent is not None:
   require(isinstance(parent,str) and len(parent)==64,'invalid parent');_,pb=self._task(org,actor,parent);pr=self._result(org,parent)
   require(pr is not None and now>=pr['as_of'],'parent incomplete or future');context={'intent':pb['intent'],'period':pb['period'],**{k:pb[k] for k in ('goals','outcome','site') if k in pb}}
  site_intent=self.sites.parse(org,text,context)
  if site_intent:p,source=site_intent,'site_scope'
  else:
   p,source=resolve(text,context,interpret)
   if context and context.get('intent')=='site_analysis' and p['intent']=='clarify':p['clarification']='site_followup_requires_explicit_scope' 
  if p['intent']=='reception':self._reception_scope(org,actor)
  if p['intent'] in ('bath_reception','camp_reception'):self._hospitality_scope(org,actor,p['intent'])
  if p['intent']=='city_capacity':
   from city_capacity import scope
   scope(self.u,actor)
  if p['intent']=='city_scenario':
   from city_scenario import scope
   p['portfolio']=scope(self,actor)
  if p['intent']=='city_brief':
   from city_brief import access
   p['city_scope']=access(self,actor)
  if p['intent']=='portfolio_import':
   self.u._role(org,actor,{'coordinator'});require(files,'portfolio attachments required')
  candidate=suggest(self.language_adapter,text,context) if p['intent']=='clarify' and 'clarification' not in p else None
  require(len(files)<=8,'attachment count');meta=[]
  for f in files:
   require(set(f)=={'name','period','raw'},'attachment fields');name=f['name'];raw=f['raw'];period=f['period'];month(period)
   require(isinstance(name,str) and 0<len(name)<=180 and '/' not in name and '\\' not in name and PurePath(name).suffix.lower() in {'.csv','.xlsx','.docx','.pdf','.png','.jpg','.jpeg'},'attachment name/type')
   require(isinstance(raw,bytes) and len(raw)<=2_000_000,'attachment size')
   require(p['intent'] in {'analysis','strategy','overview','mission','site_analysis','portfolio_import'} and period in {p['period'],prior(p['period'])},'attachment period/intent')
   require(p['intent'] not in {'site_analysis','portfolio_import'} or PurePath(name).suffix.lower()=='.csv','site attachments require explicit site CSV')
   meta.append({'name':name,'period':period,'sha256':hashlib.sha256(raw).hexdigest()})
  if files or p['intent'] in {'strategy','mission'}:self.u._role(org,actor,{'coordinator'})
  require(assumptions is None or p['intent'] in {'strategy','mission'},'unexpected assumptions')
  require(assumptions is None or isinstance(assumptions,dict),'assumptions type')
  require(assumptions is None or 'goals' not in p or 'strategy' in p['goals'],'unexpected assumptions for composed task')
  from task_plan import compile_steps
  planned=list(compile_steps(p['goals'],meta)) if 'goals' in p else None
  request=request or uuid.uuid4().hex;require(isinstance(request,str) and 0<len(request)<=160,'request id');require(_scheduled or not request.startswith(('watch:','event-watch:')),'reserved scheduled request')
  tid=digest([org,actor,request]);b={'text':text,'intent':p['intent'],'period':p['period'],'at':now,'files':meta,'assumptions':assumptions,'parent':parent,'resolution':source,'suggestion':candidate,**{k:p[k] for k in ('outcome','clarification','site','portfolio','city_scope') if k in p},**({'goals':p['goals'],'planned_steps':planned} if 'goals' in p else {})};h=digest(b)
  with self.db:
   self.db.execute('BEGIN IMMEDIATE');old=self.db.execute('SELECT hash,body FROM work_tasks WHERE id=?',(tid,)).fetchone()
   if old:
    _,original=self._task(org,actor,tid)
    require(now>=original['at'] and all(original.get(key)==b.get(key) for key in ('text','files','assumptions','parent')),'request collision')
    return tid
   self.db.execute('INSERT INTO work_tasks VALUES(?,?,?,?,?)',(tid,org,actor,canonical(b),h))
   for n,f in enumerate(files):self.db.execute('INSERT INTO work_files VALUES(?,?,?)',(tid,n,f['raw']))
   self._event(org,'submitted:'+tid,{'kind':'work_submitted','hash':h,'actor':actor,'at':now})
  return tid
 def _task(self,org,actor,tid,*,review=False):
  self._role(org,actor);r=self.db.execute('SELECT * FROM work_tasks WHERE org=? AND id=?',(org,tid)).fetchone()
  require(r is not None,'task scope denied')
  b=json.loads(r['body']);require(r['owner']==actor or (review and self.k._actor(org,actor)=='reviewer' and (b['intent']=='strategy' or (b['intent']=='mission' and ('goals' not in b or 'strategy' in b['goals'])))),'task scope denied');require(digest(b)==r['hash'],'task integrity');self._bound(org,'submitted:'+tid,r['hash'])
  if b['intent']=='reception':self._reception_scope(org,actor)
  if b['intent'] in ('bath_reception','camp_reception'):self._hospitality_scope(org,actor,b['intent'])
  if b['intent']=='city_capacity':
   from city_capacity import scope
   scope(self.u,actor)
  if b['intent']=='city_scenario':
   from city_scenario import scope
   require(b.get('portfolio')==scope(self,actor),'portfolio scope changed')
  if b['intent']=='city_brief':
   from city_brief import access
   require(b.get('city_scope')==access(self,actor),'city brief scope changed')
  return r,b
 def _result(self,org,tid):
  row=self.db.execute('SELECT body,hash FROM work_results WHERE task=?',(tid,)).fetchone()
  if not row:return None
  b=json.loads(row[0]);require(digest(b)==row[1],'result integrity');self._bound(org,'result:'+tid,row[1]);return b
 def run(self,org,actor,tid,now):
  row,b=self._task(org,actor,tid);self.u._time(now);require(now>=b['at'],'task clock');old=self._result(org,tid)
  if old:return old
  if b['intent']=='mission':return self.missions.run(org,actor,tid,now)
  steps=[];data={};status='complete';p=b['period'];kind=b['intent']
  # Verify all attachment bytes before the first staging write.
  rawfiles=[]
  for n,m in enumerate(b['files']):
   r=self.db.execute('SELECT raw FROM work_files WHERE task=? AND n=?',(tid,n)).fetchone();require(r is not None and hashlib.sha256(r[0]).hexdigest()==m['sha256'],'attachment integrity');rawfiles.append(r[0])
  try:
   if kind=='clarify':status='needs_input';data={'reason':b.get('clarification','unknown_intent'),'examples':list(EXAMPLES),'suggestion':b.get('suggestion')}
   elif kind in ('bath_reception','camp_reception'):
    data['hospitality']=self.hospitality.report(org,actor,kind.split('_')[0],now);steps.append({'step':'hospitality_review','hash':digest(data['hospitality'])})
   elif kind=='reception':
    reception,site=self._reception_scope(org,actor);data['reception']=reception.report(org,actor,site,now);steps.append({'step':'reception_review','hash':digest(data['reception'])})
   elif kind=='city_capacity':
    from city_capacity import report
    data['city_capacity']=report(self.u,actor,now);steps.append({'step':'city_capacity','hash':digest(data['city_capacity'])})
   elif kind=='city_scenario':
    from city_scenario import report
    data['city_scenario']=report(self,actor,p,now);steps.append({'step':'city_scenario','hash':digest(data['city_scenario'])})
    if data['city_scenario']['gaps']:status='needs_input';data['reason']='portfolio_evidence_incomplete'
   elif kind=='city_brief':
    from city_brief import report
    data['city_brief']=report(self,actor,p,now);steps.append({'step':'city_brief','hash':digest(data['city_brief'])})
    if not data['city_brief']['evidence_complete_for_budget']:status='needs_input';data['reason']='portfolio_evidence_incomplete'
   elif kind=='portfolio_import':
    data['portfolio_import']=self.sites.ingest_portfolio(org,actor,[(m['period'],raw) for m,raw in zip(b['files'],rawfiles)],now);steps.append({'step':'stage_portfolio','hash':digest(data['portfolio_import'])})
   elif kind=='site_analysis':
    site=b['site'];self.sites.scope(org,actor,site)
    if rawfiles:
     ids=self.sites.ingest_many(org,actor,site,[(m['period'],raw) for m,raw in zip(b['files'],rawfiles)],now)
     steps.append({'step':'stage_site_documents','sources':[dict(m,batch=bid) for m,bid in zip(b['files'],ids)]})
    data['site_report']=self.sites.report(org,actor,site,p,now);steps.append({'step':'analyze_site','hash':digest(data['site_report'])})
    if not data['site_report']['current']['facts'] or data['site_report']['current']['conflicts'] or data['site_report']['previous']['conflicts']:
     status='needs_input';data['reason']='site_evidence_missing_or_conflicting'
   elif kind=='strategy' and b['assumptions'] is None:status='needs_input';data={'reason':'explicit_scenario_required'}
   else:
    if rawfiles:
     self.u._role(org,actor,{'coordinator'});sources=[]
     for m,raw in zip(b['files'],rawfiles):
      bid=self.s.a.data.ingest_document(org,actor,m['period'],raw,PurePath(m['name']).suffix.lower(),now);sources.append({**m,'batch':bid})
      from corrections import source
      imported=source(self.s.a.data,org,actor,bid)['body']
      if 'ocr' in imported:sources[-1]['ocr']=imported['ocr']
     steps.append({'step':'stage_documents','sources':sources})
    if kind in {'analysis','strategy','overview'}:
     data['report']=self.s.a.report(org,actor,p,now);steps.append({'step':'analyze','hash':digest(data['report'])})
     if any('ocr' in src for step in steps for src in step.get('sources',[])):
      status='needs_input';data['reason']='OCR: independent review and structured correction required'
     elif kind=='strategy':
      rid,d=self.s.propose(org,actor,p,b['assumptions'],now);data['proposal']=rid;data['dossier']=d;steps.append({'step':'plan_and_check','hash':rid});status='awaiting_review' if d['plan']['status']=='review_candidate' else 'blocked'
    if kind in {'inbox','overview'}:data['jobs']=self.u.inbox(org,actor);steps.append({'step':'read_scoped_inbox'})
    if kind in {'contracts','overview'}:
     ids=[json.loads(r[0])['id'] for r in self.db.execute('SELECT body FROM svc_contract') if json.loads(r[0])['client']==org];data['contracts']=self.s.e.contract_snapshot(org,actor,ids,now);steps.append({'step':'reconcile_existing_snapshots'})
     # Only already reconciled snapshots, no automatic invoice submission.
     for c in data['contracts']:
      r=self.db.execute('SELECT result FROM svc_invoice WHERE contract=?',(c['id'],)).fetchone()
      if r:c['reconciliation']=json.loads(r[0])
  except Rejected as e:status='blocked';data['reason']=str(e)
  result={'status':status,'intent':kind,'as_of':now,'steps':steps,'data':data,'mode':'sandbox','payment_authorized':False};h=digest(result)
  with self.db:
   self.db.execute('BEGIN IMMEDIATE');require(self._result(org,tid) is None,'task already executed');self.db.execute('INSERT INTO work_results VALUES(?,?,?)',(tid,canonical(result),h));self._event(org,'result:'+tid,{'kind':'work_result','hash':h,'actor':actor,'at':now})
  return result
 def inspect(self,org,actor,tid):
  row,b=self._task(org,actor,tid,review=True);r=self._result(org,tid);approval=None
  if r and r['status']=='awaiting_review':
   p=self.db.execute('SELECT incident,reviewer FROM strategic_reviews WHERE org=? AND id=?',(org,r['data']['proposal'])).fetchone();require(p is not None,'missing proposal');approval=dict(p) if p['incident'] else None
  result={'id':tid,'owner':row['owner'],'request':b,'result':r,'approval':approval}
  if b['intent']=='mission':
   result['progress']=self.missions.progress(org,tid);result['planned_steps']=list(self.missions.plan(b))
  origin=self.events.origin(org,row['owner'],tid)
  if origin:result['event_origin']=origin
  return result
 def thread(self,org,actor,tid):
  out=[];seen=set()
  while tid is not None:
   require(tid not in seen and len(out)<100,'thread limit');seen.add(tid)
   self._task(org,actor,tid);t=self.inspect(org,actor,tid);out.append(t);tid=t['request'].get('parent')
  return list(reversed(out))
 def history(self,org,actor):
  self._role(org,actor);out=[]
  for r in self.db.execute('SELECT id,body FROM work_tasks WHERE org=? AND owner=? ORDER BY rowid DESC LIMIT 50',(org,actor)):
   if json.loads(r['body'])['intent']=='reception':
    try:self._reception_scope(org,actor)
    except Rejected:continue
   if json.loads(r['body'])['intent']=='city_capacity':
    from city_capacity import scope
    try:scope(self.u,actor)
    except Rejected:continue
   if json.loads(r['body'])['intent'] in ('bath_reception','camp_reception'):
    try:self._hospitality_scope(org,actor,json.loads(r['body'])['intent'])
    except Rejected:continue
   if json.loads(r['body'])['intent'] in ('city_scenario','city_brief'):
    try:self._task(org,actor,r['id'])
    except Rejected:continue
   out.append(self.inspect(org,actor,r['id']))
  return out
 def approve(self,org,actor,tid,now):
  self.u._role(org,actor,{'reviewer'});row,b=self._task(org,actor,tid,review=True);require(actor!=row['owner'],'independent review');
  if getattr(self,'principal_guard',None):self.principal_guard(org,row['owner'])
  if b['intent']=='mission':self.events.validate_mission(org,row['owner'],tid);self.missions.checkpoints(org,tid)
  r=self._result(org,tid);require(r and r['status']=='awaiting_review','no reviewable plan');return self.s.approve_review(org,actor,r['data']['proposal'],now)
 def watch(self,org,actor,text,interval,now):
  self._role(org,actor);self.u._time(now);p=interpret(text)
  if p['intent']=='reception':self._reception_scope(org,actor)
  if p['intent'] in ('bath_reception','camp_reception'):self._hospitality_scope(org,actor,p['intent'])
  if p['intent']=='city_capacity':
   from city_capacity import scope
   scope(self.u,actor)
  if p['intent']=='city_scenario':
   from city_scenario import scope
   scope(self,actor)
  if p['intent']=='city_brief':
   from city_brief import access
   p['city_scope']=access(self,actor)
  require(p['intent'] in READ and type(interval) is int and 1<=interval<=10080,'read-only watch / cadence');b={'text':text,'interval':interval,'start':now,**({'city_scope':p['city_scope']} if p['intent']=='city_brief' else {})};h=digest(b);wid=digest([org,actor,h])
  with self.db:
   self.db.execute('BEGIN IMMEDIATE');r=self.db.execute('SELECT hash FROM work_watches WHERE id=?',(wid,)).fetchone()
   if r:require(r[0]==h,'watch integrity');self._bound(org,'watch:'+wid,h);return wid
   self.db.execute('INSERT INTO work_watches VALUES(?,?,?,?,?)',(wid,org,actor,canonical(b),h));self._event(org,'watch:'+wid,{'kind':'watch_created','hash':h,'actor':actor,'at':now})
  return wid
 def stop(self,org,actor,wid,now):
  self._role(org,actor);self.u._time(now)
  with self.db:
   self.db.execute('BEGIN IMMEDIATE');r=self.db.execute('SELECT body,hash FROM work_watches WHERE id=? AND org=? AND owner=?',(wid,org,actor)).fetchone();require(r is not None,'watch scope');b=json.loads(r[0]);require(digest(b)==r[1] and now>=b['start'],'watch integrity/time');self._bound(org,'watch:'+wid,r[1]);old=self.db.execute('SELECT at FROM work_watch_stops WHERE id=?',(wid,)).fetchone()
   if old:return
   self.db.execute('INSERT INTO work_watch_stops VALUES(?,?)',(wid,now));self._event(org,'watch_stop:'+wid,{'kind':'watch_stopped','actor':actor,'at':now})
 def watches(self,org,actor):
  self._role(org,actor);out=[]
  for r in self.db.execute('SELECT w.*,s.at stopped FROM work_watches w LEFT JOIN work_watch_stops s ON s.id=w.id WHERE w.org=? AND w.owner=?',(org,actor)):
   b=json.loads(r['body']);require(digest(b)==r['hash'],'watch integrity');self._bound(org,'watch:'+r['id'],r['hash'])
   if 'city_scope' in b:
    from city_brief import access
    try:require(b['city_scope']==access(self,actor),'city brief scope changed')
    except Rejected:
     out.append({'id':r['id'],'text':'Városvezetői figyelés – jogosultság hiányzik','interval':b['interval'],'start':b['start'],'stopped':r['stopped']});continue
   out.append({'id':r['id'],**b,'stopped':r['stopped']})
  return out
 def tick(self,now):
  self.u._time(now);out=[]
  for w in self.db.execute('SELECT * FROM work_watches WHERE id NOT IN (SELECT id FROM work_watch_stops)').fetchall():
   org,actor=w['org'],w['owner'];b=json.loads(w['body']);require(digest(b)==w['hash'],'watch integrity');self._bound(org,'watch:'+w['id'],w['hash']);require(interpret(b['text'])['intent'] in READ,'watch intent')
   try:
    self._role(org,actor)
    if interpret(b['text'])['intent']=='reception':self._reception_scope(org,actor)
    if interpret(b['text'])['intent'] in ('bath_reception','camp_reception'):self._hospitality_scope(org,actor,interpret(b['text'])['intent'])
    if interpret(b['text'])['intent']=='city_capacity':
     from city_capacity import scope
     scope(self.u,actor)
    if interpret(b['text'])['intent']=='city_scenario':
     from city_scenario import scope
     scope(self,actor)
    if interpret(b['text'])['intent']=='city_brief':
     from city_brief import access
     require(b.get('city_scope')==access(self,actor),'city brief scope changed')
   except Rejected:continue
   slot=(now-b['start'])//b['interval']
   if slot<1:continue
   last=self.db.execute('SELECT max(slot) FROM work_watch_runs WHERE watch=?',(w['id'],)).fetchone()[0]
   if last is not None and slot<last:continue
   # Run only the latest due slot; no historical backlog storm after downtime.
   req='watch:'+w['id']+':'+str(slot);tid=digest([org,actor,req]);existing=self.db.execute('SELECT id FROM work_tasks WHERE id=?',(tid,)).fetchone()
   if not existing:self.submit(org,actor,b['text'],now,request=req,_scheduled=True)
   _,task=self._task(org,actor,tid);require(task['text']==b['text'] and task['intent'] in READ and not task['files'] and task['assumptions'] is None and task.get('parent') is None and task.get('city_scope')==b.get('city_scope'),'scheduled task collision')
   with self.db:self.db.execute('INSERT OR IGNORE INTO work_watch_runs VALUES(?,?,?)',(w['id'],slot,tid))
   if self._result(org,tid) is None:out.append((tid,self.run(org,actor,tid,now)))
  return out

EXAMPLES=('Elemezd 2026-11 havi működését','Készíts intézkedési tervet 2026-11','Mutasd a feladatokat','Ellenőrizd a vagyonvédelmi szerződéseket')
