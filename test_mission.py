import json,pytest
from citizen import Rejected
from mission import COMMAND,STEPS
from test_work import make,O,P
from test_analyst import add
from work_demo import open_demo,DEMO_ASSUMPTIONS
from work import interpret

TEXT=COMMAND.format(period=P)
def start(w,a=None,**kw):return w.submit(O,'c',TEXT,2,assumptions=a,**kw)
def advance(w,t,n,now=2):
 for _ in range(n):assert w.missions.advance(O,'c',t,now) is None

def test_full_mission():
 k,w,a=make();t=start(w,a);r=w.run(O,'c',t,2);assert r['status']=='awaiting_review' and set(r['data'])=={'report','jobs','contracts','proposal','dossier'};assert [s['step'] for s in r['steps']]==list(STEPS);assert not w.u.inbox(O,'c');i=w.approve(O,'r',t,3);assert w.approve(O,'r',t,4)==i and len(w.u.inbox(O,'c'))==1 and k.verify();assert w.run(O,'c',t,4)==r

def test_resume_database(tmp_path):
 p=tmp_path/'work.db';w=open_demo(p);t=start(w,DEMO_ASSUMPTIONS);advance(w,t,2);previous=w.missions.checkpoints(O,t);w.db.close();w=open_demo(p);assert w.missions.checkpoints(O,t)==previous;assert w.run(O,'c',t,3)['status']=='awaiting_review';assert len(w.missions.checkpoints(O,t))==5 and w.k.verify();w.db.close()

def test_no_assumptions():
 k,w,a=make();t=start(w);r=w.run(O,'c',t,2);assert r['status']=='needs_input' and r['data']['reason']=='explicit_scenario_required' and 'report' in r['data'] and 'dossier' not in r['data'];pytest.raises(Rejected,w.approve,O,'r',t,3)

def test_changed_data():
 k,w,a=make();t=start(w,a);advance(w,t,4);add(w.s.a,[('energy_cost','HUF',3000)],now=3);r=w.missions.advance(O,'c',t,3);assert r['status']=='blocked' and 'changed' in r['data']['reason'] and 'proposal' not in r['data'] and k.verify()

def test_stale_after_completion():
 k,w,a=make();t=start(w,a);w.run(O,'c',t,2);add(w.s.a,[('energy_cost','HUF',3000)],now=3);pytest.raises(Rejected,w.approve,O,'r',t,4);assert not w.u.inbox(O,'c')

@pytest.mark.parametrize('mutation',["DELETE FROM work_mission_steps WHERE n=0","UPDATE work_mission_steps SET body='{}' WHERE n=0","UPDATE work_mission_steps SET n=4 WHERE n=0"])
def test_tamper(mutation):
 k,w,a=make();t=start(w,a);advance(w,t,1);w.db.execute(mutation);w.db.commit();pytest.raises((Rejected,KeyError),w.missions.advance,O,'c',t,3)

@pytest.mark.parametrize('actor',['r','d'])
def test_coordinator_only(actor):
 k,w,a=make();pytest.raises(Rejected,w.submit,O,actor,TEXT,2,assumptions=a)

def test_scope():
 k,w,a=make();t=start(w,a);advance(w,t,1);pytest.raises(Rejected,w.missions.advance,O,'d',t,3);pytest.raises(Rejected,w.missions.advance,'maintenance','c',t,3);pytest.raises(Rejected,w.approve,O,'r',t,3)

def test_watch_read_only():
 k,w,a=make();pytest.raises(Rejected,w.watch,O,'c',TEXT,1,2);pytest.raises(Rejected,w.events.create,O,'c',TEXT,2)

def test_model_suggestion_only():
 k,w,a=make();w.language_adapter=lambda _: {'intent':'mission','period':P};t=w.submit(O,'c','Csinálj mindent',2);r=w.run(O,'c',t,2);assert r['status']=='needs_input' and r['data']['suggestion']==TEXT and not w.u.inbox(O,'c')

def test_context():
 k,w,a=make();t=start(w,a);w.run(O,'c',t,2);f=w.submit(O,'c','Elemezd újra',3,parent=t);assert w.run(O,'c',f,3)['intent']=='analysis';assert len(w.thread(O,'c',f))==2

def test_ocr_pending():
 from pathlib import Path
 from PIL import Image,ImageDraw
 from io import BytesIO
 k,w,a=make();im=Image.new('RGB',(800,300),'white');ImageDraw.Draw(im).text((40,40),'energy_cost 12345',fill='black');b=BytesIO();im.save(b,format='PNG');t=start(w,a,files=[{'name':'scan.png','period':P,'raw':b.getvalue()}]);r=w.run(O,'c',t,2);assert r['status']=='needs_input' and 'OCR' in r['data']['reason'] and 'proposal' not in r['data'] and k.verify()

def test_retry_after_final_checkpoint():
 k,w,a=make();t=start(w,a);advance(w,t,4);finish=w.missions._finish
 def crash(*args):raise RuntimeError('simulated stop')
 w.missions._finish=crash
 with pytest.raises(RuntimeError):w.missions.advance(O,'c',t,2)
 assert len(w.missions.checkpoints(O,t))==5 and w._result(O,t) is None
 w.missions._finish=finish;assert w.missions.advance(O,'c',t,3)['status']=='awaiting_review';assert k.verify()

def test_http(tmp_path):
 import subprocess,sys,urllib.request,re
 p=subprocess.Popen([sys.executable,'work_demo.py','--db',str(tmp_path/'http.db'),'--port','0'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 try:
  url=p.stdout.readline().strip().split()[-1];html=urllib.request.urlopen(url,timeout=10).read().decode();token=re.search("const token='([^']+)'",html)[1]
  def call(action,actor='c',**extra):
   req=urllib.request.Request(url+'/api',data=json.dumps({'org':O,'actor':actor,'action':action,**extra}).encode(),headers={'Content-Type':'application/json','X-Citizen-Token':token});return json.load(urllib.request.urlopen(req,timeout=10))
  t=call('submit',text=TEXT,demo_assumptions=True);assert not t['result'] and len(t['progress'])==0
  for _ in range(5):
   old=len(t['progress']);t=call('resume',id=t['id']);assert len(t['progress'])>=min(old+1,5)
   if t['result']:break
  assert t['result']['status']=='awaiting_review';assert call('history',actor='r')['reviews'][0]['id']==t['id'];assert call('approve',actor='r',id=t['id'])['incident']
 finally:p.terminate();p.communicate(timeout=10)

def test_contract_changed():
 from contract_ops import ContractOps
 k,w,a=make();t=start(w,a);advance(w,t,4);ContractOps(w.u).provision({'id':'new-contract','provider':'security_provider','client':O,'rate':1000,'mode':'sandbox','windows':[{'site':'demo','start':0,'end':60}]});r=w.missions.advance(O,'c',t,3);assert r['status']=='blocked' and 'contracts changed' in r['data']['reason']

def test_approval_checkpoint_deleted():
 k,w,a=make();t=start(w,a);w.run(O,'c',t,2);w.db.execute('DELETE FROM work_mission_steps WHERE n=3');w.db.commit();pytest.raises(Rejected,w.approve,O,'r',t,3);assert not w.u.inbox(O,'c')
