import pytest
from citizen import Rejected,digest
from city_capacity import report,COMMAND
from test_urban import setup,ROUTES,RES
from work import Work
from nyirbator_security import demo


def add(u,org,cat,id,site='pool',now=0):return u.report(org,'c',id,[cat],site,now)
def test_competing_priority_no_mutation():
 k,u=setup();a=add(u,'maintenance','routine','a');b=add(u,'maintenance','urgent','b');anchor=k.anchor();r=report(u,'d',0);assert r['reason_counts']=={'candidate':1,'competing_candidate':1};assert r['candidate_offers'][0]['job']==digest([b,0]);assert k.anchor()==anchor and all(j['state']=='queued' for j in r['jobs'])
def test_occupied_and_dependency():
 k,u=setup();u.report('tourism','c','a',['inspect','restore'],'pool',0);u.offer('c',0);add(u,'maintenance','urgent','b');r=report(u,'d',0);assert r['reason_counts']=={'dependency':1,'offered':1,'resource_busy':1};assert not r['candidate_offers']
def test_close_releases_capacity():
 k,u=setup();add(u,'maintenance','urgent','a');add(u,'maintenance','routine','b');[(t,_)]=u.offer('c',0);u.accept('maintenance','c',t,1);u.close('maintenance','r',t,'checked',2);r=report(u,'d',2);assert r['open_count']==1 and r['reason_counts']=={'candidate':1}
def test_due_boundary():
 k,u=setup();add(u,'maintenance','urgent','a');assert report(u,'d',20)['overdue_count']==0 and report(u,'d',21)['overdue_count']==1
def test_no_compatible():
 k,u=setup(res={'review':('maintenance',{'review'},{'maintenance'})});add(u,'maintenance','urgent','a');assert report(u,'d',1)['reason_counts']=={'no_compatible_resource':1}
def test_hidden_site():
 k,u=setup();add(u,'tourism','inspect','a',site='secret');r=report(u,'d',0);assert r['jobs'][0]['site'] is None and r['candidate_offers'][0]['site'] is None and 'secret' not in str(r)
def test_future_rejected():
 k,u=setup();add(u,'maintenance','urgent','a',now=10);pytest.raises(Rejected,report,u,'d',9)
@pytest.mark.parametrize('actor',['c','r','unknown'])
def test_role(actor):
 k,u=setup();w=Work(u);pytest.raises(Rejected,w.submit,'dispatch',actor,COMMAND,1)
def test_work_and_dot():
 k,u=setup();w=Work(u);t=w.submit('dispatch','d',COMMAND,1);assert w.run('dispatch','d',t,1)['data']['city_capacity']['open_count']==0;wid=w.watch('dispatch','d',COMMAND,5,1);add(u,'maintenance','urgent','a',now=2);assert not w.tick(5);[(t,r)]=w.tick(6);assert r['data']['city_capacity']['open_count']==1 and not w.tick(6);w.stop('dispatch','d',wid,7);assert not w.tick(11) and k.verify()
def test_revoked_scope_history_and_dot():
 k,u=setup();w=Work(u);t=w.submit('dispatch','d',COMMAND,1);w.run('dispatch','d',t,1);w.watch('dispatch','d',COMMAND,1,1);other=w.submit('dispatch','d','Mutasd a feladatokat',1);w.run('dispatch','d',other,1);k.db.execute("UPDATE actors SET role='reviewer' WHERE org='tourism' AND id='d'");k.db.commit();pytest.raises(Rejected,w.inspect,'dispatch','d',t);assert [x['id'] for x in w.history('dispatch','d')]==[other] and not w.tick(2)
def test_site_jobs_real_and_hidden():
 k,u=setup();w=Work(u,sites={('maintenance','bath'):'Bath',('maintenance','camp'):'Camp'});add(u,'maintenance','routine','a','bath');add(u,'maintenance','routine','b','camp');add(u,'tourism','inspect','c','bath');r=w.sites.report('maintenance','c','bath','2026-11',1);assert len(r['open_jobs'])==1 and r['open_jobs'][0]['site']=='bath'
def test_site_closed_excluded():
 k,u=setup();w=Work(u,sites={('maintenance','bath'):'Bath'});add(u,'maintenance','urgent','a','bath');[(t,_)]=u.offer('c',0);u.accept('maintenance','c',t,1);u.close('maintenance','r',t,'checked',2);assert not w.sites.report('maintenance','c','bath','2026-11',2)['open_jobs']
def test_guard_and_municipal_daily_chain():
 k,u,s,_=demo(contract_review=True);s.note('security_provider','g1','demo-facility','a','maintenance','private',1);iid=s.route('security_provider','c','demo-facility','a',2);assert s.route('security_provider','c','demo-facility','a',3)==iid;s.note('dispatch','c','demo-public','b','waste','private',3);s.route('dispatch','c','demo-public','b',3);r=report(u,'d',3);assert r['open_count']==3 and len(r['candidate_offers'])==2 and r['reason_counts']['dependency']==1 and 'private' not in str(r);assert k.verify()

def test_retry_across_clock_and_same_result():
 k,u=setup();w=Work(u);t=w.submit('dispatch','d',COMMAND,1,request='client-retry');r=w.run('dispatch','d',t,1);a=k.anchor();assert w.submit('dispatch','d',COMMAND,2,request='client-retry')==t and w.run('dispatch','d',t,2)==r and k.anchor()==a;pytest.raises(Rejected,w.submit,'dispatch','d','Mutasd a feladatokat',2,request='client-retry')
def test_retry_changed_attachment():
 from test_site_intelligence import setup as site_setup,Q,file
 k,w=site_setup();t=w.submit('tourism','c',Q,2,request='same',files=[file()]);w.run('tourism','c',t,2);assert w.submit('tourism','c',Q,3,request='same',files=[file()])==t;pytest.raises(Rejected,w.submit,'tourism','c',Q,3,request='same',files=[file(v={'visits':1})])
def test_retry_backward_clock():
 k,u=setup();w=Work(u);w.submit('dispatch','d',COMMAND,2,request='same');pytest.raises(Rejected,w.submit,'dispatch','d',COMMAND,1,request='same')
def test_http_city_capacity(tmp_path):
 import subprocess,sys,urllib.request,re,json
 p=subprocess.Popen([sys.executable,'work_demo.py','--db',str(tmp_path/'http.db'),'--port','0'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 try:
  url=p.stdout.readline().strip().split()[-1];html=urllib.request.urlopen(url,timeout=10).read().decode();token=re.search("const token='([^']+)'",html)[1]
  def call(action,**extra):
   req=urllib.request.Request(url+'/api',data=json.dumps({'org':'dispatch','actor':'d','action':action,**extra}).encode(),headers={'Content-Type':'application/json','X-Citizen-Token':token});return json.load(urllib.request.urlopen(req,timeout=10))
  t=call('submit',text=COMMAND,request='repeat');assert t['result']['data']['city_capacity']['open_count']==3;assert call('submit',text=COMMAND,request='repeat')['id']==t['id'];assert call('history')['tasks'][0]['id']==t['id'];assert call('watch',text=COMMAND,interval=60)['id']
 finally:p.terminate();p.communicate(timeout=10)
