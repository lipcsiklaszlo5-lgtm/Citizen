"""Evidence-to-action bridge; same SQLite transaction and audit log as Kernel.
Candidate links are never treated as identity proofs; no financial action exists.
Callers must be authenticated by a future trusted service boundary.
"""
import json, re
from citizen import Kernel, Rejected, canonical, digest
from discovery import ROLE_ORDER, signature, days

class CityOps:
 def __init__(self,k,routes=()):
  self.k=k; self.db=k.db; self.routes=frozenset(routes)
  self.db.executescript('''
  CREATE TABLE IF NOT EXISTS city_cases(org TEXT,id TEXT,rev TEXT,body TEXT,PRIMARY KEY(org,id));
  CREATE TABLE IF NOT EXISTS city_reviews(org TEXT,id TEXT,case_id TEXT,rev TEXT,owner TEXT,state TEXT,reason TEXT,importer TEXT,PRIMARY KEY(org,id));
  CREATE TABLE IF NOT EXISTS city_handoffs(id TEXT PRIMARY KEY,src TEXT,dst TEXT,task TEXT,rev TEXT,reason TEXT,state TEXT);
  CREATE TABLE IF NOT EXISTS city_attest(org TEXT,task TEXT,body TEXT,PRIMARY KEY(org,task));
  ''')
 def _role(self,org,actor,allowed):
  if self.k._actor(org,actor) not in allowed: raise Rejected('role denied')
 def _snapshot(self,org,c):
  rs=c['records']; anchor=[r for r in rs if r['role']=='request']
  if len(anchor)!=1 or anchor[0]['source']!=c['anchor']: raise Rejected('anchor')
  a=anchor[0]
  if len({r['role'] for r in rs})!=len(rs) or any(r['role'] not in ROLE_ORDER for r in rs):raise Rejected('stage')
  if any(r['org']!=org or signature(r)!=signature(a) or not 0<=days(a,r)<=14 for r in rs):raise Rejected('identity scope')
  if any(not re.fullmatch('[a-f0-9]{64}',r.get('sha256','')) or not r.get('source') or type(r['amount'])!=int or r['amount']<=0 for r in rs):raise Rejected('evidence metadata')
  if len({(r['source'],r['sha256']) for r in rs})!=len(rs):raise Rejected('duplicate evidence')
  by={r['role']:r for r in rs}; missing=[r for r in ROLE_ORDER if r not in by]; dates=[by[r]['date'] for r in ROLE_ORDER if r in by]
  ambiguous=sorted(set(c.get('ambiguous_sources',[])))
  reason='ambiguous' if ambiguous else 'conflict' if len({r['amount'] for r in rs})>1 or dates!=sorted(dates) else 'missing' if missing else 'identity_confirmation'
  return {'anchor':a['source'],'records':sorted(rs,key=lambda r:ROLE_ORDER.index(r['role'])),'missing':missing,'ambiguous_sources':ambiguous,'reason':reason}
 def ingest(self,org,actor,cases,now):
  # Whole batch atomic, no external side effects. Stable case id across revisions.
  with self.db:
   self.db.execute('BEGIN IMMEDIATE');self._role(org,actor,{'coordinator'})
   result=[];seen=set()
   for c in cases:
    body=self._snapshot(org,c); cid=digest([org,body['anchor']]); rev=digest(body); tid=digest([cid,rev]);
    if cid in seen:raise Rejected('duplicate case in batch')
    seen.add(cid)
    old=self.db.execute('SELECT rev FROM city_cases WHERE org=? AND id=?',(org,cid)).fetchone()
    if old and old['rev']==rev:result.append(tid);continue
    if self.db.execute('SELECT 1 FROM city_reviews WHERE org=? AND id=?',(org,tid)).fetchone():raise Rejected('historical snapshot replay')
    self.db.execute("UPDATE city_handoffs SET state='superseded' WHERE src=? AND task IN (SELECT id FROM city_reviews WHERE org=? AND case_id=?)",(org,org,cid))
    self.db.execute("UPDATE city_reviews SET state='superseded' WHERE org=? AND case_id=? AND state!='superseded'",(org,cid))
    self.db.execute('INSERT OR REPLACE INTO city_cases VALUES(?,?,?,?)',(org,cid,rev,canonical(body)))
    self.db.execute('INSERT INTO city_reviews VALUES(?,?,?,?,?,?,?,?)',(org,tid,cid,rev,None,'open',body['reason'],actor))
    self.k._append(org,'city:ingest:'+tid,{'kind':'city_evidence_snapshot','case':cid,'task':tid,'revision':rev,'body':body,'actor':actor,'at':now})
    result.append(tid)
   return result
 def _task(self,org,tid):
  r=self.db.execute('SELECT * FROM city_reviews WHERE org=? AND id=?',(org,tid)).fetchone()
  if not r:raise Rejected('unknown task')
  return dict(r)
 def assign(self,org,actor,tid,reviewer,now):
  with self.db:
   self.db.execute('BEGIN IMMEDIATE');self._role(org,actor,{'coordinator'});self._role(org,reviewer,{'reviewer'})
   t=self._task(org,tid)
   if t['state']!='open' or reviewer in (actor,t['importer']):raise Rejected('assignment denied')
   self.db.execute("UPDATE city_reviews SET owner=?,state='assigned' WHERE org=? AND id=?",(reviewer,org,tid))
   return self.k._append(org,'city:assign:'+tid,{'kind':'city_assign','task':tid,'actor':actor,'reviewer':reviewer,'at':now})
 def review(self,org,actor,tid,revision,outcome,attestations,note,now):
  with self.db:
   self.db.execute('BEGIN IMMEDIATE');self._role(org,actor,{'reviewer'});t=self._task(org,tid)
   c=self.db.execute('SELECT rev,body FROM city_cases WHERE org=? AND id=?',(org,t['case_id'])).fetchone()
   if t['state']!='assigned' or t['owner']!=actor or t['rev']!=revision or c['rev']!=revision:raise Rejected('stale or unauthorized review')
   body=json.loads(c['body']);
   if digest(body)!=revision:raise Rejected('snapshot integrity')
   if outcome not in ('identity_attested','rejected','unresolved') or not isinstance(note,str) or not note.strip():raise Rejected('review fields')
   if outcome=='identity_attested':
    # Explicit human attestation of independent references, not verification of the references themselves.
    if t['reason']!='identity_confirmation':raise Rejected('unresolved document issues')
    targets={digest(r) for r in body['records'] if r['role']!='request'}
    if set(attestations)!=targets or any(not isinstance(v,str) or not v.strip() for v in attestations.values()):raise Rejected('independent reference required per candidate link')
   event={'kind':'city_review','task':tid,'case':t['case_id'],'revision':revision,'actor':actor,'outcome':outcome,'references':attestations,'note':note,'at':now}
   self.db.execute('INSERT INTO city_attest VALUES(?,?,?)',(org,tid,canonical(event)))
   self.db.execute('UPDATE city_reviews SET state=? WHERE org=? AND id=?',(outcome,org,tid))
   return self.k._append(org,'city:review:'+tid,event)
 def graph(self,org,actor):
  self._role(org,actor,{'coordinator','reviewer','director'})
  nodes={};edges=[]
  def node(kind,key,**attrs):
   i=digest([org,kind,key]);nodes[i]={'id':i,'type':kind,**attrs};return i
  def edge(a,b,kind):edges.append({'from':a,'to':b,'type':kind})
  o=node('Organization',org,name=org)
  for c in self.db.execute('SELECT * FROM city_cases WHERE org=? ORDER BY id',(org,)):
   b=json.loads(c['body']);
   if digest(b)!=c['rev']:raise Rejected('snapshot integrity')
   ci=node('Case',c['id'],case_id=c['id'],revision=c['rev'],reason=b['reason']);edge(o,ci,'owns')
   for r in b['records']:
    d=node('Evidence',digest(r),source=r['source'],sha256=r['sha256'],stage=r['role']);edge(ci,d,'candidate_evidence' if r['role']!='request' else 'anchor_evidence')
    for key,kind in [('site','Facility'),('vendor','Supplier'),('work','Activity')]:edge(d,node(kind,r[key],name=r[key]),'references')
   for t in self.db.execute('SELECT * FROM city_reviews WHERE org=? AND case_id=? AND rev=?',(org,c['id'],c['rev'])):
    ti=node('Task',t['id'],task_id=t['id'],state=t['state'],owner=t['owner'],reason=t['reason']);edge(ci,ti,'requires_review')
    if t['owner']:edge(ti,node('Actor',t['owner'],name=t['owner']),'assigned_to')
  return {'nodes':list(nodes.values()),'edges':edges,'financial_authorizations':0}
 def overview(self,actor,orgs):
  # Explicit role membership in every requested unit; no implicit citywide privilege.
  for org in orgs:self._role(org,actor,{'director'})
  out={}
  for org in sorted(set(orgs)):
   out[org]={r['state']:r['n'] for r in self.db.execute('SELECT state,COUNT(*) n FROM city_reviews WHERE org=? GROUP BY state',(org,)) if r['state']!='superseded'}
  return out

 def refer(self,src,actor,tid,dst,now):
  with self.db:
   self.db.execute('BEGIN IMMEDIATE');self._role(src,actor,{'coordinator'})
   if src==dst or (src,dst) not in self.routes:raise Rejected('handoff route denied')
   self.k.model(dst);t=self._task(src,tid)
   if t['state'] not in ('open','assigned'):raise Rejected('task not active')
   hid=digest([src,dst,tid,t['rev']]);old=self.db.execute('SELECT id FROM city_handoffs WHERE id=?',(hid,)).fetchone()
   if old:return hid
   self.db.execute('INSERT INTO city_handoffs VALUES(?,?,?,?,?,?,?)',(hid,src,dst,tid,t['rev'],t['reason'],'pending'))
   # Destination log does not include document IDs, case ID, filenames, supplier or amounts.
   self.k._append(src,'city:refer:'+hid,{'kind':'city_refer','handoff':hid,'task':tid,'destination':dst,'actor':actor,'at':now})
   self.k._append(dst,'city:receive:'+hid,{'kind':'city_receive','handoff':hid,'source_org':src,'reason':t['reason'],'at':now})
   return hid
 def inbox(self,org,actor):
  self._role(org,actor,{'coordinator','director'})
  return [dict(r) for r in self.db.execute('SELECT id,src,reason,state FROM city_handoffs WHERE dst=? ORDER BY id',(org,))]
 def accept(self,org,actor,hid,now):
  with self.db:
   self.db.execute('BEGIN IMMEDIATE');self._role(org,actor,{'coordinator'})
   r=self.db.execute('SELECT * FROM city_handoffs WHERE dst=? AND id=?',(org,hid)).fetchone()
   if not r or r['state']!='pending':raise Rejected('unknown or inactive handoff')
   t=self._task(r['src'],r['task'])
   if t['state'] not in ('open','assigned') or t['rev']!=r['rev']:raise Rejected('stale handoff')
   self.db.execute("UPDATE city_handoffs SET state='accepted' WHERE id=?",(hid,))
   self.k._append(org,'city:accept:'+hid,{'kind':'city_accept','handoff':hid,'actor':actor,'at':now})
   self.k._append(r['src'],'city:accepted:'+hid,{'kind':'city_accepted','handoff':hid,'destination':org,'at':now})
