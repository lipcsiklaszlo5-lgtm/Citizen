import json,re,sqlite3,subprocess,sys,time,urllib.request
import pytest
from citizen import Rejected
from responsibility import Responsibility
from test_mission import start,advance,TEXT
from test_work import make,O
from work_demo import open_demo,DEMO_ASSUMPTIONS
from mission import STEPS

def drain(w,worker,now,limit=4):
 for _ in range(100):
  worker.tick(now,limit)
  if not w.db.execute('SELECT 1 FROM work_tasks t LEFT JOIN work_results r ON t.id=r.task WHERE r.task IS NULL AND json_extract(t.body,\'$.intent\')=\'mission\'').fetchone():return
 raise AssertionError('queue did not drain')

def test_multiple_missions():
 k,w,a=make();ids=[start(w,a) for _ in range(9)];worker=Responsibility(w)
 assert len(worker.tick(2,3))==3
 assert sum(len(w.missions.checkpoints(O,t)) for t in ids)==3
 drain(w,worker,2,3)
 assert all(w._result(O,t)['status']=='awaiting_review' for t in ids)
 assert all(len(w.missions.checkpoints(O,t))==len(STEPS) for t in ids)
 assert not w.u.inbox(O,'c') and not worker.tick(2) and k.verify()

def test_role_rechecked_and_fault_isolated():
 k,w,a=make();bad=start(w,a);good=w.submit('maintenance','c',TEXT,2);worker=Responsibility(w)
 worker.tick(2);w.db.execute("UPDATE actors SET role='guard' WHERE org=? AND id='c'",(O,));w.db.commit()
 for _ in range(10):worker.tick(3)
 assert len(w.missions.checkpoints(O,bad))==1 and w._result(O,bad) is None
 assert worker.errors[bad]['error']=='Rejected' and w._result('maintenance',good)['status']=='needs_input'

def test_corrupt_checkpoint_does_not_block_other_task():
 k,w,a=make();bad=start(w,a);good=start(w,a);advance(w,bad,1);w.db.execute('UPDATE work_mission_steps SET body=\'{}\' WHERE task=?',(bad,));w.db.commit();worker=Responsibility(w)
 for _ in range(10):worker.tick(3,1)
 assert bad in worker.errors and w._result(O,bad) is None and w._result(O,good)['status']=='awaiting_review'

def test_transient_retry():
 k,w,a=make();t=start(w,a);worker=Responsibility(w);original=w.missions.advance
 def fail(*args):raise RuntimeError('transient')
 w.missions.advance=fail;assert not worker.tick(2);assert worker.errors[t]['retry_at']==3
 w.missions.advance=original;assert not worker.tick(2);drain(w,worker,3);assert not worker.errors and w._result(O,t)['status']=='awaiting_review'

def test_no_autorun_other_intents():
 k,w,a=make();t=w.submit(O,'c','Mutasd a feladatokat',2);assert not Responsibility(w).tick(2) and w._result(O,t) is None

def test_no_future_execution():
 k,w,a=make();t=w.submit(O,'c',TEXT,10,assumptions=a);worker=Responsibility(w);assert not worker.tick(9);assert not w.missions.checkpoints(O,t);drain(w,worker,10)

@pytest.mark.parametrize('n',[0,-1,33,True])
def test_bound(n):
 k,w,a=make();pytest.raises(Rejected,Responsibility(w).tick,2,n)

def test_restart_after_terminal_checkpoint(tmp_path):
 p=tmp_path/'terminal.db';w=open_demo(p);t=start(w,DEMO_ASSUMPTIONS);advance(w,t,4);original=w.missions._finish
 def fail(*args):raise RuntimeError('stop')
 w.missions._finish=fail;Responsibility(w).tick(3);assert len(w.missions.checkpoints(O,t))==5 and not w._result(O,t);w.db.close();w=open_demo(p);assert Responsibility(w).tick(4)[0]['status']=='awaiting_review';assert len(w.missions.checkpoints(O,t))==5 and w.k.verify();w.db.close()

def test_server_without_browser_and_restart(tmp_path):
 db=tmp_path/'idle.db'
 def launch():
  p=subprocess.Popen([sys.executable,'work_demo.py','--db',str(db),'--port','0'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
  return p,p.stdout.readline().strip().split()[-1]
 def stop(p):p.terminate();p.communicate(timeout=10)
 def wait_for(query,args=(),predicate=bool):
  end=time.monotonic()+15
  while time.monotonic()<end:
   with sqlite3.connect(db,timeout=2) as c:r=c.execute(query,args).fetchone()[0]
   if predicate(r):return r
   time.sleep(.05)
  raise AssertionError('background worker timeout')
 p,url=launch()
 try:
  html=urllib.request.urlopen(url,timeout=10).read().decode();token=re.search("const token='([^']+)'",html)[1]
  req=urllib.request.Request(url+'/api',data=json.dumps({'org':O,'actor':'c','action':'submit','text':TEXT,'demo_assumptions':True}).encode(),headers={'Content-Type':'application/json','X-Citizen-Token':token});t=json.load(urllib.request.urlopen(req,timeout=10))['id']
  # No HTTP resume, history or polling requests after submit.
  count=wait_for('SELECT count(*) FROM work_mission_steps WHERE task=?',(t,),lambda n:n>=2);assert count<5
 finally:stop(p)
 p,_=launch()
 try:
  wait_for('SELECT count(*) FROM work_results WHERE task=?',(t,))
  with sqlite3.connect(db) as c:
   assert json.loads(c.execute('SELECT body FROM work_results WHERE task=?',(t,)).fetchone()[0])['status']=='awaiting_review'
   assert c.execute('SELECT count(*) FROM work_mission_steps WHERE task=?',(t,)).fetchone()[0]==5
   assert c.execute('SELECT count(*) FROM strategic_reviews WHERE incident IS NOT NULL').fetchone()[0]==0
 finally:stop(p)
 w=open_demo(db);assert w.k.verify();w.db.close()
