import json,pytest
from citizen import Rejected,digest
from test_work import make,O,P,add,raw
from work import EXAMPLES
from work_demo import open_demo

def test_data_event():
 k,w,a=make();wid=w.events.create(O,'c',EXAMPLES[0],3);assert not w.events.tick(3)
 add(w.s.a,[('receivables','HUF',50)],now=4);r=w.events.tick(5);assert len(r)==1 and r[0][1]['status']=='complete';assert not w.events.tick(6) and k.verify();assert w.events.list(O,'c')[0]['id']==wid

def test_coalesce():
 k,w,a=make();wid=w.events.create(O,'c',EXAMPLES[0],3)
 for i in range(5):add(w.s.a,[('receivables','HUF',50+i)],now=4+i)
 assert len(w.events.tick(10))==1 and not w.events.tick(11)
 b=json.loads(w.db.execute('SELECT body FROM work_event_batches').fetchone()[0]);assert len(b['events'])==5 and k.verify()

def test_stop_and_scope():
 k,w,a=make();wid=w.events.create(O,'c',EXAMPLES[0],3);pytest.raises(Rejected,w.events.stop,O,'d',wid,4);assert not w.events.list(O,'d');w.events.stop(O,'c',wid,4);add(w.s.a,[('receivables','HUF',50)],now=5);assert not w.events.tick(6) and k.verify()

@pytest.mark.parametrize('text',[EXAMPLES[1],'Töröld az adatokat','Mutasd a teljes képet'])
def test_disallowed(text):
 k,w,a=make();pytest.raises(Rejected,w.events.create,O,'c',text,3)

def test_role_revoked():
 k,w,a=make();w.events.create(O,'c',EXAMPLES[0],3);add(w.s.a,[('receivables','HUF',50)],now=4);w.db.execute("UPDATE actors SET role='guard' WHERE org=? AND id='c'",(O,));w.db.commit();assert not w.events.tick(5)

def test_other_org_no_trigger():
 k,w,a=make();w.events.create(O,'c',EXAMPLES[0],3)
 with w.db:k._append('maintenance','analyst:batch:other',{'kind':'data_staging'})
 assert not w.events.tick(4)

def test_namespace_filter():
 k,w,a=make();w.events.create(O,'c',EXAMPLES[0],3)
 with w.db:k._append(O,'unrelated',{'kind':'data_staging'})
 assert not w.events.tick(4)

def test_job_event():
 from nyirbator_security import demo
 from work import Work
 k,u,sec,_=demo();w=Work(u);w.events.create('maintenance','c',EXAMPLES[2],3)
 sec.note('security_provider','g1','demo-facility','new','maintenance','synthetic',4);sec.route('security_provider','c','demo-facility','new',4)
 r=w.events.tick(5);assert len(r)==1 and r[0][1]['data']['jobs'] and k.verify()

def test_restart(tmp_path):
 p=tmp_path/'db';w=open_demo(p);wid=w.events.create(O,'c',EXAMPLES[0],3);add(w.s.a,[('receivables','HUF',50)],now=4);w.db.close();w=open_demo(p);assert len(w.events.tick(5))==1;w.db.close();w=open_demo(p);assert not w.events.tick(6) and w.k.verify();w.db.close()

def test_pending_recovery(monkeypatch):
 k,w,a=make();w.events.create(O,'c',EXAMPLES[0],3);add(w.s.a,[('receivables','HUF',50)],now=4);original=w.run
 def fail(*a,**kw):raise RuntimeError('interruption')
 monkeypatch.setattr(w,'run',fail);pytest.raises(RuntimeError,w.events.tick,5);monkeypatch.setattr(w,'run',original);assert len(w.events.tick(6))==1 and len(w.history(O,'c'))==1 and not w.events.tick(7) and k.verify()

def test_tamper():
 k,w,a=make();w.events.create(O,'c',EXAMPLES[0],3);w.db.execute("UPDATE work_event_watches SET body='{}'");w.db.commit();pytest.raises(Rejected,w.events.tick,4)

def test_llm_transport():
 from local_language import LocalLanguage
 from http.server import HTTPServer,BaseHTTPRequestHandler
 from threading import Thread
 calls=[]
 class H(BaseHTTPRequestHandler):
  def do_POST(self):
   calls.append((self.path,json.loads(self.rfile.read(int(self.headers['Content-Length'])))));raw=json.dumps({'choices':[{'message':{'content':json.dumps({'intent':'analysis','period':P})}}]}).encode();self.send_response(200);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
 srv=HTTPServer(('127.0.0.1',0),H);thread=Thread(target=srv.serve_forever,daemon=True);thread.start()
 try:
  k,w,a=make();w.language_adapter=LocalLanguage(srv.server_port);t=w.submit(O,'c','Nézz már rá a pénzügyekre',3);r=w.run(O,'c',t,3);assert r['status']=='needs_input' and r['data']['suggestion'] and not r['steps'];assert calls[0][0]=='/v1/chat/completions';payload=json.loads(calls[0][1]['messages'][1]['content']);assert set(payload)=={'text','context','allowed_intents'} and k.verify()
 finally:srv.shutdown();srv.server_close();thread.join()

def test_contract_event():
 from contract_ops import ContractOps
 k,w,a=make();w.events.create(O,'c',EXAMPLES[3],3);c=ContractOps(w.u);c.provision({'id':'guarding','provider':'security_provider','client':O,'rate':1000,'mode':'sandbox','windows':[{'site':'demo','start':0,'end':60}]});assert len(w.events.tick(4))==1
 c.claim('security_provider','c','guarding',{'id':'claim','site':'demo','worker':'g1','start':0,'end':5,'evidence':'synthetic'},5);assert not w.events.tick(5)
 c.confirm(O,'r','guarding','claim',6);r=w.events.tick(6);assert len(r)==1 and len(r[0][1]['data']['contracts'])==1 and k.verify()

def test_batch_limit():
 k,w,a=make();w.events.create(O,'c',EXAMPLES[0],3)
 for i in range(101):add(w.s.a,[('receivables','HUF',i)],now=4+i)
 assert len(w.events.tick(110))==1 and len(w.events.tick(111))==1 and not w.events.tick(112)
 assert [len(json.loads(r[0])['events']) for r in w.db.execute('SELECT body FROM work_event_batches ORDER BY end_seq')]==[100,1] and k.verify()

def test_task_collision():
 k,w,a=make();wid=w.events.create(O,'c',EXAMPLES[0],3);add(w.s.a,[('receivables','HUF',50)],now=4);end=k.anchor()[0]
 t=w.submit(O,'c',EXAMPLES[1],5,request=f'event-watch:{wid}:{end}',assumptions=a,_scheduled=True)
 pytest.raises(Rejected,w.events.tick,5);assert w.inspect(O,'c',t)['result'] is None and not w.u.inbox(O,'c')

def test_http_event_watch(tmp_path):
 import subprocess,sys,urllib.request,re
 p=subprocess.Popen([sys.executable,'work_demo.py','--db',str(tmp_path/'http.db'),'--port','0'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 try:
  url=p.stdout.readline().strip().split()[-1];html=urllib.request.urlopen(url,timeout=10).read().decode();token=re.search("const token='([^']+)'",html)[1]
  def call(action,**extra):
   req=urllib.request.Request(url+'/api',data=json.dumps({'org':O,'actor':'c','action':action,**extra}).encode(),headers={'Content-Type':'application/json','X-Citizen-Token':token});return json.load(urllib.request.urlopen(req,timeout=10))
  wid=call('event_watch',text=EXAMPLES[0])['id'];assert call('history')['watches'][0]['trigger']=='event';assert call('stop_event',id=wid)['stopped'];assert call('history')['watches'][0]['stopped'] is not None
 finally:p.terminate();p.communicate(timeout=10)

@pytest.mark.parametrize('request_id',['event-watch:abc','watch:abc'])
def test_reserved_request(request_id):
 k,w,a=make();pytest.raises(Rejected,w.submit,O,'c',EXAMPLES[0],3,request=request_id)

def test_visible_origin():
 k,w,a=make();wid=w.events.create(O,'c',EXAMPLES[0],3);add(w.s.a,[('receivables','HUF',50)],now=4);t,_=w.events.tick(5)[0];origin=w.inspect(O,'c',t)['event_origin'];assert origin['watch']==wid and len(origin['events'])==1 and k.verify()
