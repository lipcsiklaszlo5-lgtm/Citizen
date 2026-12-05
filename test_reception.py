import pytest
from citizen import Rejected
from nyirbator_security import demo
from work import Work
from work_demo import open_demo
O='security_provider';S='demo-facility';A='demo-key';COMMAND='Ellenőrizd a portaszolgálatot'
@pytest.fixture
def env():
 k,u,s,x=demo();yield k,u,s,s.reception;k.db.close()
def arrival(r,at=1,due=5,visit='v1',ref='ref1',req='in1'):
 return r.arrive(O,'g1',S,req,visit,ref,due,at)
def issue(s,now=1):
 p=s.propose(O,'g1',S,A,'holder','issue',now);s.confirm(O,'holder',p,now+1)
def ret(s,now=8,guard='g1'):
 p=s.propose(O,guard,S,A,'holder','return',now);s.confirm(O,'holder',p,now+1)
def test_visit_boundary(env):
 k,u,s,r=env;arrival(r);assert not r.report(O,'c',S,5)['open_visits'][0]['overdue'];assert r.report(O,'c',S,6)['open_visits'][0]['overdue'];r.depart(O,'g1',S,'out','v1',7);assert not r.report(O,'r',S,7)['open_visits'];assert k.verify()
def test_exact_retry(env):
 k,u,s,r=env;a=arrival(r);anchor=k.anchor();assert arrival(r)==a and k.anchor()==anchor
 with pytest.raises(Rejected):arrival(r,due=6)
def test_duplicate_and_revisit(env):
 k,u,s,r=env;arrival(r)
 with pytest.raises(Rejected):arrival(r,at=2,visit='v2',req='in2')
 r.depart(O,'g1',S,'out','v1',3);arrival(r,at=4,visit='v2',req='in2');assert len(r.report(O,'c',S,6)['open_visits'])==1
@pytest.mark.parametrize('actor,site',[('g2',S),('c',S),('g1','foreign')])
def test_unauthorized_arrival(env,actor,site):
 k,u,s,r=env
 with pytest.raises(Rejected):r.arrive(O,actor,site,'in','v','ref',4,1)
def test_unknown_departure(env):
 k,u,s,r=env
 with pytest.raises(Rejected):r.depart(O,'g1',S,'out','unknown',1)
def test_duplicate_departure(env):
 k,u,s,r=env;arrival(r);r.depart(O,'g1',S,'out','v1',3);anchor=k.anchor();r.depart(O,'g1',S,'out','v1',3);assert k.anchor()==anchor
 with pytest.raises(Rejected):r.depart(O,'g1',S,'out2','v1',4)
def test_clock_and_invalid_deadline(env):
 k,u,s,r=env;arrival(r,at=3,due=5)
 with pytest.raises(Rejected):r.depart(O,'g1',S,'out','v1',2)
 with pytest.raises(Rejected):r.report(O,'c',S,2)
 with pytest.raises(Rejected):arrival(r,at=6,due=5,visit='v2',req='in2')
def test_midnight(env):
 k,u,s,r=env;arrival(r,at=1439,due=1441);assert r.report(O,'c',S,1442)['open_visits'][0]['overdue'];r.depart(O,'g1',S,'out','v1',1443)
def test_due_key_revision(env):
 k,u,s,r=env;issue(s);r.key_due(O,'g1',S,'due',A,1,5,3);assert not r.report(O,'c',S,5)['keys'][0]['overdue'];assert r.report(O,'c',S,6)['keys'][0]['overdue'];ret(s);issue(s,10);assert r.report(O,'c',S,12)['keys'][0]['due'] is None
 with pytest.raises(Rejected):r.key_due(O,'g1',S,'stale',A,1,20,12)
def test_lost_issued_key(env):
 k,u,s,r=env;issue(s);r.missing(O,'g1',S,'lost',A,'evidence',3);assert s._asset(O,S,A)['holder']=='holder'
 with pytest.raises(Rejected):r.resolve_key(O,'r',S,'resolve',A,'found',4)
 ret(s);assert r.report(O,'c',S,10)['keys'][0]['missing_reported']
 with pytest.raises(Rejected):s.propose(O,'g1',S,A,'holder','issue',10)
 r.resolve_key(O,'r',S,'resolve',A,'found',11);issue(s,12);assert not r.report(O,'r',S,14)['keys'][0]['missing_reported']
def test_missing_invalidates_pending(env):
 k,u,s,r=env;p=s.propose(O,'g1',S,A,'holder','issue',1);r.missing(O,'g1',S,'lost',A,'evidence',2);r.resolve_key(O,'r',S,'resolve',A,'found',3)
 with pytest.raises(Rejected):s.confirm(O,'holder',p,4)
 assert s._asset(O,S,A)['holder'] is None
@pytest.mark.parametrize('actor',['g1','c','other'])
def test_review_independent(env,actor):
 k,u,s,r=env;r.missing(O,'g1',S,'lost',A,'evidence',1)
 with pytest.raises(Rejected):r.resolve_key(O,actor,S,'resolve',A,'found',2)
def test_late_handover(env):
 k,u,s,r=env;r.shift_due(O,'c',S,'shift',0,4,1);assert not r.report(O,'c',S,4)['handover_overdue'];assert r.report(O,'c',S,5)['handover_overdue'];assert s._shift(O,S)['holder']=='g1';h=s.propose_handover(O,'g1','g2',S,6);s.confirm_handover(O,'g2',h,7);assert r.report(O,'c',S,8)['handover_due'] is None
def test_handover_stale_visitor(env):
 k,u,s,r=env;h=s.propose_handover(O,'g1','g2',S,0);arrival(r)
 with pytest.raises(Rejected):s.confirm_handover(O,'g2',h,2)
 h=s.propose_handover(O,'g1','g2',S,3);s.confirm_handover(O,'g2',h,4);r.depart(O,'g2',S,'out','v1',5);assert not r.report(O,'c',S,5)['open_visits']
@pytest.mark.parametrize('tamper',["DELETE FROM sec_notes WHERE id='reception:in1'","UPDATE sec_notes SET body='{}' WHERE id='reception:in1'"])
def test_materialization_integrity(env,tamper):
 k,u,s,r=env;arrival(r);k.db.execute(tamper);k.db.commit()
 with pytest.raises(Rejected):r.report(O,'c',S,5)
def test_reserved_namespace(env):
 k,u,s,r=env
 with pytest.raises(Rejected):s.note(O,'g1',S,'reception:fake','contractor_arrival','x',1)
def test_work_dot(env):
 k,u,s,r=env;arrival(r);w=Work(u);tid=w.submit(O,'c',COMMAND,2);assert w.run(O,'c',tid,2)['data']['reception']['open_visits'][0]['visit']=='v1';wid=w.watch(O,'c',COMMAND,2,2);assert not w.tick(3);assert not w.tick(4)[0][1]['data']['reception']['open_visits'][0]['overdue'];assert w.tick(6)[0][1]['data']['reception']['open_visits'][0]['overdue'];assert not w.tick(6);w.stop(O,'c',wid,7);assert not w.tick(8);assert k.verify()
def test_wrong_org_work(env):
 k,u,s,r=env;w=Work(u)
 with pytest.raises(Rejected):w.submit('tourism','c',COMMAND,1)
 with pytest.raises(Rejected):w.watch('tourism','c',COMMAND,1,1)
def test_report_minimization(env):
 k,u,s,r=env;arrival(r,ref='private_ref');b=r.report(O,'c',S,2);assert 'private_ref' not in str(b) and b['source_notes']
def test_restart(tmp_path):
 p=tmp_path/'db';w=open_demo(p);arrival(w.u.security_ops.reception,at=2);w.watch(O,'c',COMMAND,2,2);w.db.close();w=open_demo(p);assert w.tick(6)[0][1]['data']['reception']['open_visits'][0]['overdue'];assert w.k.verify();w.db.close()
def test_auth_revokes_watch_and_history(tmp_path):
 from local_auth import LocalAuth
 w=open_demo(tmp_path/'db');a=LocalAuth(w);a.provision('receiver',O,'c','test-only-long-password');w.principal_guard=a.authorize_principal;arrival(w.u.security_ops.reception,at=2);wid=w.watch(O,'c',COMMAND,1,2);tid=w.tick(3)[0][0];a.disable('receiver');assert not w.tick(4)
 with pytest.raises(Rejected):w.inspect(O,'c',tid)
 w.db.close()
def test_http_report(tmp_path):
 import subprocess,sys,urllib.request,urllib.error,re,json
 from local_auth import LocalAuth
 p=tmp_path/'db';w=open_demo(p);a=LocalAuth(w);a.provision('receiver',O,'c','test-only-long-password');arrival(w.u.security_ops.reception,at=2);w.db.close()
 proc=subprocess.Popen([sys.executable,'work_secure.py','--db',str(p),'serve','--port','0'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 try:
  url=proc.stdout.readline().strip().split()[-1];html=urllib.request.urlopen(url,timeout=10).read().decode();token=re.search("const token='([^']+)'",html)[1];cookie=''
  def api(action,**data):
   nonlocal cookie
   req=urllib.request.Request(url+'/api',data=json.dumps({'action':action,**data}).encode(),headers={'Content-Type':'application/json','X-Citizen-Token':token,'Cookie':cookie})
   with urllib.request.urlopen(req,timeout=10) as res:
    if res.headers.get('Set-Cookie'):cookie=res.headers['Set-Cookie'].split(';')[0]
    return json.load(res)
  api('login',username='receiver',password='test-only-long-password');result=api('submit',text=COMMAND,request='reception-http');assert result['result']['data']['reception']['open_visits'][0]['overdue'];api('watch',text=COMMAND,interval=2);assert api('history')['watches'];api('logout')
  with pytest.raises(urllib.error.HTTPError):api('history')
 finally:
  proc.terminate();proc.communicate(timeout=10)
