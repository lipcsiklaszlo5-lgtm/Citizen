"""Organization-scoped event-triggered Work; explicit mission watches queue work.
Single local worker, no automatic approval.
"""
import json
from citizen import canonical,digest,Rejected
from analyst import require

# Match both internal request namespace and event type; never consume Work's own output.
DATA={'data_staging','correction_approved'}
JOBS={'urban_routed','urban_offer','urban_accept','urban_close','urban_withdraw','urban_overdue'}
CONTRACTS={'contract_sandbox','service_attestation','contract_reconciliation'}
TYPES={'analysis':DATA,'inbox':JOBS,'contracts':CONTRACTS,'overview':DATA|JOBS|CONTRACTS}

def matches(r,intent):
 b=json.loads(r['body']);kind=b.get('kind');req=r['request']
 return kind in TYPES[intent] and ((kind in DATA and req.startswith('analyst:')) or (kind in JOBS and req.startswith('urban:')) or (kind in CONTRACTS and req.startswith('contract:')))

class EventWatches:
 def __init__(self,w):
  self.w=w;self.db=w.db
  self.db.executescript('''CREATE TABLE IF NOT EXISTS work_event_watches(id TEXT PRIMARY KEY,org TEXT,owner TEXT,body TEXT,hash TEXT);
  CREATE TABLE IF NOT EXISTS work_event_stops(id TEXT PRIMARY KEY,at INTEGER);
  CREATE TABLE IF NOT EXISTS work_event_batches(watch TEXT, end_seq INTEGER,body TEXT,hash TEXT,PRIMARY KEY(watch,end_seq));''')
 def _definition(self,r):
  b=json.loads(r['body']);require(digest(b)==r['hash'],'event watch integrity');self.w._bound(r['org'],'event_watch:'+r['id'],r['hash']);return b
 def _stop(self,r):
  s=self.db.execute('SELECT at FROM work_event_stops WHERE id=?',(r['id'],)).fetchone()
  if s:self.w._bound(r['org'],'event_stop:'+r['id'],digest([r['id'],s[0]]))
  elif self.db.execute('SELECT 1 FROM events WHERE org=? AND request=?',(r['org'],'work:event_stop:'+r['id'])).fetchone():raise Rejected('missing event watch stop')
  return None if s is None else s[0]
 def create(self,org,actor,text,now):
  return self._create(org,actor,text,now,False,None)
 def create_mission(self,org,actor,text,now,*,assumptions=None):
  return self._create(org,actor,text,now,True,assumptions)
 def _create(self,org,actor,text,now,mission,assumptions):
  from delegation import resolve,command
  from work import interpret
  self.w._role(org,actor);self.w.u._time(now);p,_=resolve(text,None,interpret)
  if not mission:
   site=self.w.sites.parse(org,text,None)
   if site:p=site;self.w.sites.scope(org,actor,p['site'])
  if mission:
   self.w.u._role(org,actor,{'coordinator'});require(p['intent']=='mission','mission responsibility requires explicit mission command');require(assumptions is None or isinstance(assumptions,dict),'scenario type')
   require(len(canonical(assumptions))<=50000,'scenario size')
   require(assumptions is None or 'goals' not in p or 'strategy' in p['goals'],'unexpected assumptions for composed task')
  else:require(p['intent'] in TYPES or p['intent'] in ('site_analysis','city_brief'),'event watch read-only')
  if p['intent']=='city_brief':
   from city_brief import access
   p['city_scope']=access(self.w,actor)
  with self.db:
   self.db.execute('BEGIN IMMEDIATE');b={'text':text if p['intent']=='site_analysis' else command(p['intent'],p['period']),'intent':p['intent'],'period':p['period'],'start':now,'cursor':self.w.k.anchor()[0]}
   if mission:b['assumptions']=assumptions
   if p['intent']=='site_analysis':b['site']=p['site']
   if p['intent']=='city_brief':b['city_scope']=p['city_scope']
   if 'goals' in p:
    from task_plan import render
    b['goals']=p['goals'];b['text']=render(p['goals'],p['period'])
   if 'outcome' in p:b['outcome']=p['outcome'];b['text']=text
   h=digest(b);wid=digest([org,actor,h]);self.db.execute('INSERT INTO work_event_watches VALUES(?,?,?,?,?)',(wid,org,actor,canonical(b),h));self.w._event(org,'event_watch:'+wid,{'kind':'work_event_watch','hash':h,'actor':actor,'at':now})
  return wid
 def list(self,org,actor):
  self.w._role(org,actor);out=[]
  for r in self.db.execute('SELECT * FROM work_event_watches WHERE org=? AND owner=?',(org,actor)).fetchall():
   b=self._definition(r)
   if b['intent']=='city_brief':
    from city_brief import access
    try:require(b['city_scope']==access(self.w,actor),'city brief scope changed')
    except Rejected:b={'text':'Városvezetői figyelés – jogosultság hiányzik','start':b['start']}
   out.append({'id':r['id'],**b,'stopped':self._stop(r),'interval':None,'trigger':'event'})
  return out
 def stop(self,org,actor,wid,now):
  self.w._role(org,actor);self.w.u._time(now)
  with self.db:
   self.db.execute('BEGIN IMMEDIATE');r=self.db.execute('SELECT * FROM work_event_watches WHERE id=? AND org=? AND owner=?',(wid,org,actor)).fetchone();require(r is not None,'event watch scope');b=self._definition(r);require(now>=b['start'],'event watch time')
   if self._stop(r) is not None:return
   self.db.execute('INSERT INTO work_event_stops VALUES(?,?)',(wid,now));self.w._event(org,'event_stop:'+wid,{'kind':'work_event_stopped','hash':digest([wid,now]),'actor':actor,'at':now})
 def origin(self,org,actor,tid):
  row=self.db.execute("SELECT b.*,w.org FROM work_event_batches b JOIN work_event_watches w ON b.watch=w.id WHERE w.org=? AND w.owner=? AND json_extract(b.body,'$.task')=?",(org,actor,tid)).fetchone()
  if row is None:return None
  b=json.loads(row['body']);require(digest(b)==row['hash'] and b['end']==row['end_seq'],'event batch integrity');self.w._bound(org,'event_batch:'+row['watch']+':'+str(b['end']),row['hash']);return {'watch':row['watch'],'events':b['events'],'at':b['at']}
 def _validate_task(self,org,actor,b,batch):
  _,task=self.w._task(org,actor,batch['task']);require(task['text']==b['text'] and task['intent']==b['intent'] and task['period']==b['period'] and task['at']==batch['at'] and not task['files'] and task['assumptions']==b.get('assumptions') and task.get('parent') is None and task.get('goals')==b.get('goals') and task.get('outcome')==b.get('outcome') and task.get('site')==b.get('site') and task.get('city_scope')==b.get('city_scope'),'event task collision')
 def validate_mission(self,org,actor,tid):
  # The audit event is the durable reverse link, including after a deleted batch.
  links=self.db.execute("SELECT request FROM events WHERE org=? AND request LIKE 'work:event_batch:%' AND json_extract(body,'$.task')=?",(org,tid)).fetchall()
  if not links:return
  require(len(links)==1,'mission origin ambiguity');_,_,wid,end=links[0][0].split(':');r=self.db.execute('SELECT * FROM work_event_watches WHERE org=? AND owner=? AND id=?',(org,actor,wid)).fetchone()
  require(r is not None,'missing mission responsibility');b=self._definition(r);require(b['intent']=='mission','invalid mission responsibility')
  row=self.db.execute('SELECT * FROM work_event_batches WHERE watch=? AND end_seq=?',(wid,int(end))).fetchone();require(row is not None,'missing mission event batch')
  batch=json.loads(row['body']);require(batch['task']==tid and batch['end']==int(end) and digest(batch)==row['hash'],'mission batch integrity');self.w._bound(org,'event_batch:'+wid+':'+end,row['hash']);self._validate_task(org,actor,b,batch)
 def _mission_match(self,e,b):
  from analyst import prior
  body=json.loads(e['body']);kind=body.get('kind');req=e['request'];periods={b['period'],prior(b['period'])}
  goals=b.get('goals')
  if goals is not None:
   if kind in DATA and not set(goals)&{'analysis','strategy'}:return False
   if kind in CONTRACTS and not set(goals)&{'contracts','strategy'}:return False
   if kind in JOBS:return 'inbox' in goals and req.startswith('urban:')
  if kind=='data_staging' and req.startswith('analyst:batch:'):
   r=self.db.execute('SELECT period,hash,body FROM analyst_batches WHERE org=? AND id=?',(e['org'],req.removeprefix('analyst:batch:'))).fetchone()
   require(r is not None and r['hash']==body.get('hash') and digest(json.loads(r['body']))==r['hash'] and json.loads(r['body'])['period']==r['period'],'mission event source integrity')
   return r['period'] in periods
  if kind=='correction_approved' and req.startswith('analyst:correction:approved:'):return body.get('period') in periods
  return kind in CONTRACTS and req.startswith('contract:')
 def tick(self,now):
  self.w.u._time(now);out=[]
  rows=self.db.execute('SELECT * FROM work_event_watches').fetchall()
  if not rows:return out
  require(self.w.k.verify(),'event ledger integrity')
  for r in rows:
   org,actor,wid=r['org'],r['owner'],r['id'];b=self._definition(r)
   if self._stop(r) is not None or now<b['start']:continue
   try:
    self.w._role(org,actor)
    if b['intent']=='mission':self.w.u._role(org,actor,{'coordinator'})
    if b['intent']=='site_analysis':self.w.sites.scope(org,actor,b['site'])
    if b['intent']=='city_brief':
     from city_brief import access
     require(b.get('city_scope')==access(self.w,actor),'city brief scope changed')
   except Rejected:continue
   if b['intent'] in {'mission','site_analysis','city_brief'}:
    n=self.db.execute('SELECT count(*) FROM work_event_batches WHERE watch=?',(wid,)).fetchone()[0];a=self.db.execute('SELECT count(*) FROM events WHERE org=? AND request LIKE ?',(org,'work:event_batch:'+wid+':%')).fetchone()[0];require(n==a,'mission batch history integrity')
   last=self.db.execute('SELECT * FROM work_event_batches WHERE watch=? ORDER BY end_seq DESC LIMIT 1',(wid,)).fetchone();cursor=b['cursor'];batch=None
   if last:
    old=json.loads(last['body']);require(digest(old)==last['hash'] and old['end']==last['end_seq'],'event batch integrity');self.w._bound(org,'event_batch:'+wid+':'+str(old['end']),last['hash']);cursor=old['end']
    if self.w._result(org,old['task']) is None:batch=old
    else:self._validate_task(org,actor,b,old)
   if batch is None:
    events=[]
    query='SELECT seq,org,request,body,hash FROM events WHERE org=? AND seq>? ORDER BY seq';args=(org,cursor)
    if b['intent']=='city_brief':
     orgs=sorted(set(b['city_scope']['organizations'])|{o for o,s in b['city_scope']['portfolio']});query='SELECT seq,org,request,body,hash FROM events WHERE org IN ('+','.join('?' for _ in orgs)+') AND seq>? ORDER BY seq';args=(*orgs,cursor)
    for e in self.db.execute(query,args):
     if b['intent']=='mission':
      if json.loads(e['body']).get('at',0)>now:break
      relevant=self._mission_match(e,b)
     elif b['intent']=='site_analysis':
      from analyst import prior
      body=json.loads(e['body']);relevant=body.get('kind')=='site_source' and e['request'].startswith('site:source:') and body.get('site')==b['site'] and body.get('period') in {b['period'],prior(b['period'])}
      if relevant and body.get('at',0)>now:break
     elif b['intent']=='city_brief':
      from analyst import prior
      body=json.loads(e['body']);relevant=body.get('kind')=='site_source' and e['request'].startswith('site:source:') and [e['org'],body.get('site')] in b['city_scope']['portfolio'] and body.get('period') in {b['period'],prior(b['period'])}
      if relevant and body.get('at',0)>now:break
     else:relevant=matches(e,b['intent'])
     if relevant:events.append({'seq':e['seq'],'hash':e['hash']})
     if len(events)>=100:break
    if not events:continue
    end=events[-1]['seq'];req='event-watch:'+wid+':'+str(end);tid=digest([org,actor,req]);batch={'end':end,'events':events,'task':tid,'request':req,'at':now};h=digest(batch)
    with self.db:
     self.db.execute('BEGIN IMMEDIATE');self.db.execute('INSERT INTO work_event_batches VALUES(?,?,?,?)',(wid,end,canonical(batch),h));self.w._event(org,'event_batch:'+wid+':'+str(end),{'kind':'work_event_batch','hash':h,'actor':actor,'at':now,**({'task':tid} if b['intent']=='mission' else {})})
   require(now>=batch['at'],'event batch clock')
   tid=batch['task'];existing=self.db.execute('SELECT id FROM work_tasks WHERE id=?',(tid,)).fetchone()
   if not existing:self.w.submit(org,actor,b['text'],batch['at'],request=batch['request'],assumptions=b.get('assumptions'),_scheduled=True)
   self._validate_task(org,actor,b,batch)
   if b['intent']=='mission':
    if not existing:out.append((tid,{'status':'queued','intent':'mission'}))
   else:out.append((tid,self.w.run(org,actor,tid,now)))
  return out
