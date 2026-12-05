import json,pytest
from citizen import Rejected,digest
from test_work import make,O,P,add
from test_mission import TEXT
from responsibility import Responsibility
from test_responsibility import drain
from work_demo import open_demo,DEMO_ASSUMPTIONS
from contract_ops import ContractOps


def start_watch(w,a=None):return w.events.create_mission(O,'c',TEXT,3,assumptions=a)
def trigger(w,now=4,value=20):return add(w.s.a,[('waste_cases','count',value)],now=now)
def queue(w,now=4):
 out=w.events.tick(now);assert len(out)==1 and out[0][1]['status']=='queued';return out[0][0]

def test_autonomous_mission():
 k,w,a=make();wid=start_watch(w,a);assert not w.events.tick(3);trigger(w);t=queue(w);assert not w.events.tick(4) and not w.missions.checkpoints(O,t)
 drain(w,Responsibility(w),4);r=w.inspect(O,'c',t);assert r['result']['status']=='awaiting_review' and len(r['progress'])==5 and r['event_origin']['watch']==wid
 assert not w.u.inbox(O,'c') and not w.events.tick(5) and k.verify();w.approve(O,'r',t,5);assert not w.events.tick(6) and k.verify()

def test_no_assumptions():
 k,w,a=make();start_watch(w);trigger(w);t=queue(w);drain(w,Responsibility(w),4);r=w._result(O,t);assert r['status']=='needs_input' and r['data']['reason']=='explicit_scenario_required' and r['data']['report'];assert not w.u.inbox(O,'c')

def test_scope_and_period():
 k,w,a=make();start_watch(w,a);add(w.s.a,[('waste_cases','count',4)],period='2026-09',now=4);add(w.s.a,[('waste_cases','count',4)],org='maintenance',now=4);assert not w.events.tick(4);add(w.s.a,[('waste_cases','count',4)],period='2026-10',now=5);assert queue(w,5)

@pytest.mark.parametrize('actor',['r','d'])
def test_creation_role(actor):
 k,w,a=make();pytest.raises(Rejected,w.events.create_mission,O,actor,TEXT,3,assumptions=a)

def test_role_revocation():
 k,w,a=make();start_watch(w,a);trigger(w);w.db.execute("UPDATE actors SET role='reviewer' WHERE org=? AND id='c'",(O,));w.db.commit();assert not w.events.tick(4)

def test_stop_new_not_running():
 k,w,a=make();wid=start_watch(w,a);trigger(w);t=queue(w);w.events.stop(O,'c',wid,5);drain(w,Responsibility(w),5);trigger(w,6,21);assert not w.events.tick(6) and w._result(O,t)['status']=='awaiting_review'

def test_no_feedback_loop_and_coalesce():
 k,w,a=make();start_watch(w,a);trigger(w);add(w.s.a,[('receivables','HUF',1000000)],now=4);t=queue(w);assert len(w.inspect(O,'c',t)['event_origin']['events'])==2
 drain(w,Responsibility(w),4);assert not w.events.tick(5);assert len(w.history(O,'c'))==1

def test_contract_trigger():
 k,w,a=make();start_watch(w,a);c=ContractOps(w.u);c.provision({'id':'guarding','provider':'security_provider','client':O,'rate':1000,'mode':'sandbox','windows':[{'site':'demo','start':0,'end':60}]});t=queue(w);drain(w,Responsibility(w),4);assert w._result(O,t)['data']['contracts'][0]['id']=='guarding'
 c.claim('security_provider','c','guarding',{'id':'claim','site':'demo','worker':'g1','start':0,'end':5,'evidence':'synthetic'},5);assert not w.events.tick(5);c.confirm(O,'r','guarding','claim',6);assert queue(w,6)!=t

def test_queued_restart(tmp_path):
 p=tmp_path/'db';w=open_demo(p);start_watch(w,DEMO_ASSUMPTIONS);trigger(w);t=queue(w);Responsibility(w).tick(4);w.db.close();w=open_demo(p);assert not w.events.tick(5);drain(w,Responsibility(w),5);assert w._result(O,t)['status']=='awaiting_review' and not w.events.tick(6) and w.k.verify();w.db.close()

def test_interruption_before_submit(monkeypatch):
 k,w,a=make();start_watch(w,a);trigger(w);original=w.submit
 def crash(*args,**kwargs):raise RuntimeError('interruption')
 monkeypatch.setattr(w,'submit',crash);pytest.raises(RuntimeError,w.events.tick,4);monkeypatch.setattr(w,'submit',original);t=queue(w,5);assert w.inspect(O,'c',t)['request']['at']==4;drain(w,Responsibility(w),5);assert not w.events.tick(6) and k.verify()

def test_new_event_during_work():
 k,w,a=make();start_watch(w,a);trigger(w);t=queue(w);worker=Responsibility(w);worker.tick(4);worker.tick(4);add(w.s.a,[('energy_cost','HUF',3000)],now=5);assert not w.events.tick(5);drain(w,worker,5);assert w._result(O,t)['status']=='blocked';t2=queue(w,5);assert t2!=t;drain(w,worker,5);assert w._result(O,t2)['status']=='blocked' and not w.events.tick(6)

@pytest.mark.parametrize('mutation',["DELETE FROM work_event_batches","UPDATE work_event_batches SET body='{}'","UPDATE work_event_watches SET body='{}'"])
def test_origin_tamper(mutation):
 k,w,a=make();start_watch(w,a);trigger(w);t=queue(w);w.db.execute(mutation);w.db.commit();worker=Responsibility(w);assert not worker.tick(4);assert t in worker.errors and not w.missions.checkpoints(O,t)

def test_collision():
 k,w,a=make();wid=start_watch(w,a);trigger(w);end=k.anchor()[0];bad=w.submit(O,'c',TEXT,4,request=f'event-watch:{wid}:{end}',_scheduled=True);pytest.raises(Rejected,w.events.tick,4);assert not Responsibility(w).tick(4) and not w.missions.checkpoints(O,bad)

def test_future_event():
 k,w,a=make();start_watch(w,a);trigger(w,8);assert not w.events.tick(7);assert queue(w,8)

def test_deleted_stop():
 k,w,a=make();wid=start_watch(w,a);w.events.stop(O,'c',wid,4);w.db.execute('DELETE FROM work_event_stops');w.db.commit();trigger(w,5);pytest.raises(Rejected,w.events.tick,5)

def test_http_mission_watch(tmp_path):
 import subprocess,sys,urllib.request,re,time,sqlite3
 p=subprocess.Popen([sys.executable,'work_demo.py','--db',str(tmp_path/'http.db'),'--port','0'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 try:
  url=p.stdout.readline().strip().split()[-1];html=urllib.request.urlopen(url,timeout=10).read().decode();token=re.search("const token='([^']+)'",html)[1]
  def call(action,**extra):
   req=urllib.request.Request(url+'/api',data=json.dumps({'org':O,'actor':'c','action':action,**extra}).encode(),headers={'Content-Type':'application/json','X-Citizen-Token':token});return json.load(urllib.request.urlopen(req,timeout=10))
  wid=call('event_mission',text=TEXT,demo_assumptions=True)['id'];assert call('history')['watches'][0]['intent']=='mission'
  import base64
  call('submit',text='Elemezd 2026-11 havi adatokat',files=[{'name':'new.csv','period':P,'base64':base64.b64encode(f'org;period;metric;unit;value\n{O};{P};waste_cases;count;20\n'.encode()).decode()}])
  # No browser requests while worker processes the event-driven mission.
  end=time.monotonic()+15
  while time.monotonic()<end:
   with sqlite3.connect(tmp_path/'http.db') as c:
    r=c.execute("SELECT r.body FROM work_results r JOIN work_tasks t ON r.task=t.id WHERE json_extract(t.body,'$.intent')='mission'").fetchone()
   if r:break
   time.sleep(.1)
  assert r and json.loads(r[0])['status']=='awaiting_review';assert call('stop_event',id=wid)['stopped']
 finally:p.terminate();p.communicate(timeout=10)
