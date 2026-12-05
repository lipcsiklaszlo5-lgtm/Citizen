"""Bounded Work mission: selected durable checkpoints, no new execution authority.
Single local worker. External writes are idempotent imports and strategic proposals.
"""
import hashlib,json
from pathlib import PurePath
from citizen import Rejected,canonical,digest
from analyst import require

STEPS=('stage_documents','analyze','read_scoped_inbox','reconcile_existing_snapshots','plan_and_check')
COMMAND='Készíts teljes működési jelentést és intézkedési tervet {period}'

class Missions:
 def __init__(self,w):
  self.w=w;self.db=w.db
  self.db.execute('''CREATE TABLE IF NOT EXISTS work_mission_steps(task TEXT, n INTEGER,body TEXT,hash TEXT,PRIMARY KEY(task,n))''')
 def plan(self,b):
  from task_plan import compile_steps
  if 'goals' not in b:return STEPS
  plan=compile_steps(b['goals'],b['files']);require(list(plan)==b.get('planned_steps'),'mission plan mismatch');return plan
 def checkpoints(self,org,tid):
  task=self.db.execute('SELECT body,hash FROM work_tasks WHERE org=? AND id=?',(org,tid)).fetchone();require(task is not None,'mission task missing')
  b=json.loads(task[0]);require(digest(b)==task[1] and b['intent']=='mission','mission task integrity');self.w._bound(org,'submitted:'+tid,task[1]);plan=self.plan(b)
  out=[]
  # Audit binding also detects a deleted checkpoint, not only modified content.
  events=self.db.execute('SELECT request FROM events WHERE org=? AND request LIKE ?',(org,'work:mission:'+tid+':%')).fetchall()
  rows=self.db.execute('SELECT * FROM work_mission_steps WHERE task=? ORDER BY n',(tid,)).fetchall()
  require(len(events)==len(rows)<=len(plan),'mission checkpoint count')
  for n,r in enumerate(rows):
   b=json.loads(r['body']);require(r['n']==n and b.get('step')==plan[n] and digest(b)==r['hash'],'mission checkpoint integrity')
   self.w._bound(org,'mission:'+tid+':'+str(n),r['hash']);require(not out or (out[-1]['at']<=b['at'] and out[-1]['status']=='running'),'mission sequence');out.append(b)
  return out
 def progress(self,org,tid):
  return [{'step':s['step'],'at':s['at'],'status':s['status']} for s in self.checkpoints(org,tid)]
 def _finish(self,org,actor,tid,steps):
  data={};display=[]
  for s in steps:
   data.update(s['data']);display.append({'step':s['step'],'at':s['at'],'status':s['status'],**s['display']})
  last=steps[-1];status=last['status'];require(status!='running','mission not finished')
  _,task=self.w._task(org,actor,tid)
  if 'outcome' in task:
   from outcome import brief
   data['outcome_brief']=brief(task['outcome'],data,status)
  result={'status':status,'intent':'mission','as_of':last['at'],'steps':display,'data':data,'mode':'sandbox','payment_authorized':False}
  h=digest(result)
  with self.db:
   self.db.execute('BEGIN IMMEDIATE');old=self.w._result(org,tid)
   if old:return old
   self.db.execute('INSERT INTO work_results VALUES(?,?,?)',(tid,canonical(result),h));self.w._event(org,'result:'+tid,{'kind':'work_result','hash':h,'actor':actor,'at':last['at']})
  return result
 def advance(self,org,actor,tid,now):
  w=self.w;_,b=w._task(org,actor,tid);require(b['intent']=='mission','not a mission');w.events.validate_mission(org,actor,tid);w.u._role(org,actor,{'coordinator'});w.u._time(now);require(now>=b['at'],'task clock')
  old=w._result(org,tid)
  if old:return old
  steps=self.checkpoints(org,tid);require(not steps or now>=steps[-1]['at'],'mission clock')
  if steps and steps[-1]['status']!='running':return self._finish(org,actor,tid,steps)
  plan=self.plan(b);n=len(steps);require(n<len(plan),'mission step limit');step=plan[n];status='running';data={};display={};p=b['period']
  try:
   if step=='stage_documents':
    rawfiles=[]
    for i,m in enumerate(b['files']):
     r=self.db.execute('SELECT raw FROM work_files WHERE task=? AND n=?',(tid,i)).fetchone();require(r is not None and hashlib.sha256(r[0]).hexdigest()==m['sha256'],'attachment integrity');rawfiles.append(r[0])
    sources=[]
    for m,raw in zip(b['files'],rawfiles):
     bid=w.s.a.data.ingest_document(org,actor,m['period'],raw,PurePath(m['name']).suffix.lower(),now)
     from corrections import source
     imported=source(w.s.a.data,org,actor,bid)['body'];sources.append({**m,'batch':bid,**({'ocr':imported['ocr']} if 'ocr' in imported else {})})
    display['sources']=sources
   elif step=='analyze':
    data['report']=w.s.a.report(org,actor,p,now);display['hash']=digest(data['report'])
   elif step=='read_scoped_inbox':data['jobs']=w.u.inbox(org,actor)
   elif step=='reconcile_existing_snapshots':
    ids=[json.loads(r[0])['id'] for r in self.db.execute('SELECT body FROM svc_contract') if json.loads(r[0])['client']==org]
    data['contracts']=w.s.e.contract_snapshot(org,actor,ids,now)
    for c in data['contracts']:
     r=self.db.execute('SELECT result FROM svc_invoice WHERE contract=?',(c['id'],)).fetchone()
     if r:c['reconciliation']=json.loads(r[0])
   else:
    # Reject changes to earlier financial evidence instead of mixing snapshots.
    completed={s['step']:s for s in steps};old_report=completed['analyze']['data']['report'];fresh=w.s.a.report(org,actor,p,now)
    require(all(old_report[key]==fresh[key] for key in ('current','previous')),'mission data changed; start a fresh task')
    if 'read_scoped_inbox' in completed:require(completed['read_scoped_inbox']['data']['jobs']==w.u.inbox(org,actor),'mission operational state changed; start a fresh task')
    ids=[json.loads(r[0])['id'] for r in self.db.execute('SELECT body FROM svc_contract') if json.loads(r[0])['client']==org]
    fresh_contracts=w.s.e.contract_snapshot(org,actor,ids,now)
    for c in fresh_contracts:
     r=self.db.execute('SELECT result FROM svc_invoice WHERE contract=?',(c['id'],)).fetchone()
     if r:c['reconciliation']=json.loads(r[0])
    require(completed['reconcile_existing_snapshots']['data']['contracts']==fresh_contracts,'mission contracts changed; start a fresh task')
    if any('ocr' in s for s in completed.get('stage_documents',{}).get('display',{}).get('sources',[])):status='needs_input';data['reason']='OCR: independent review and structured correction required'
    elif b['assumptions'] is None:status='needs_input';data['reason']='explicit_scenario_required'
    else:
     rid,d=w.s.propose(org,actor,p,b['assumptions'],now);data={'proposal':rid,'dossier':d};display['hash']=rid;status='awaiting_review' if d['plan']['status']=='review_candidate' else 'blocked'
   if status=='running' and n==len(plan)-1:
    sources=[src for cp in steps for src in cp['display'].get('sources',[])]
    if any('ocr' in src for src in sources):status='needs_input';data['reason']='OCR: independent review and structured correction required'
    else:status='complete'
  except Rejected as e:status='blocked';data['reason']=str(e)
  checkpoint={'step':step,'at':now,'status':status,'data':data,'display':display};h=digest(checkpoint)
  with self.db:
   self.db.execute('BEGIN IMMEDIATE');require(len(self.checkpoints(org,tid))==n,'mission concurrent advance');self.db.execute('INSERT INTO work_mission_steps VALUES(?,?,?,?)',(tid,n,canonical(checkpoint),h));w._event(org,'mission:'+tid+':'+str(n),{'kind':'work_mission_checkpoint','hash':h,'actor':actor,'at':now})
  if status!='running':return self._finish(org,actor,tid,steps+[checkpoint])
  return None
 def run(self,org,actor,tid,now):
  for _ in range(len(STEPS)+1):
   r=self.advance(org,actor,tid,now)
   if r is not None:return r
  raise Rejected('mission step limit')
