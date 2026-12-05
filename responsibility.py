"""Bounded local mission runner on the single server event loop.
Durable tasks/checkpoints are the queue; retry diagnostics are process-local.
No threads, new permissions or automatic approval.
"""
from citizen import Rejected

class Responsibility:
 def __init__(self, work):
  self.w=work;self.db=work.db;self.cursor=0;self.errors={}
 def tick(self,now,limit=4):
  self.w.u._time(now)
  if type(limit) is not int or not 1<=limit<=32:raise Rejected('worker limit')
  sql="""SELECT t.rowid AS queue_position,t.id,t.org,t.owner FROM work_tasks t
    LEFT JOIN work_results r ON r.task=t.id WHERE r.task IS NULL
    AND CASE WHEN json_valid(t.body) THEN json_extract(t.body,'$.intent')='mission' ELSE 0 END
    AND t.rowid>? ORDER BY t.rowid LIMIT ?"""
  rows=self.db.execute(sql,(self.cursor,limit)).fetchall()
  if not rows and self.cursor:
   self.cursor=0;rows=self.db.execute(sql,(0,limit)).fetchall()
  out=[]
  for row in rows:
   self.cursor=row['queue_position'];tid=row['id'];org=row['org'];actor=row['owner']
   if tid in self.errors and now<self.errors[tid]['retry_at']:continue
   try:
    _,body=self.w._task(org,actor,tid)
    if body['at']>now:continue
    result=self.w.missions.advance(org,actor,tid,now)
    self.errors.pop(tid,None)
    out.append({'task':tid,'status':result['status'] if result else 'running'})
   except Exception as exc:
    self.db.rollback()
    self.errors[tid]={'error':type(exc).__name__,'retry_at':now+1}
  for tid in list(self.errors):
   if self.db.execute('SELECT 1 FROM work_results WHERE task=?',(tid,)).fetchone():self.errors.pop(tid,None)
  return out
