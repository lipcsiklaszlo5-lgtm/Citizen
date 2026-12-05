import json,pytest
from citizen import Kernel,Rejected
from urban import UrbanOps
from prediction import PredictionOps,fit
from benchmark_prediction import make
from cityops import CityOps
from benchmark_cityops import *

ROUTES={('tourism','inspect'):('maintenance','tech',4,30),('tourism','restore'):('tourism','tech',3,90),('maintenance','routine'):('maintenance','tech',1,180),('maintenance','urgent'):('maintenance','tech',5,20)}
RES={'van':('maintenance',{'tech'},{'maintenance','tourism'})}
def setup(routes=None,res=None,path=':memory:'):
 k=Kernel(path);spec=json.load(open('nyirbator.json'))
 for org in ('dispatch','tourism','maintenance'):
  k.install(org,spec)
  for a,r in [('c','coordinator'),('r','reviewer'),('d','director')]:k.actor(org,a,r)
 return k,UrbanOps(k,routes or ROUTES,res or RES)
@pytest.fixture
def u():return setup()
def report(o,ext='1',cats=('inspect','restore'),now=0):return o.report('tourism','c',ext,cats,'pool',now)
def test_idempotent(u):
 k,o=u;i=report(o);a=k.anchor();assert report(o)==i and a==k.anchor()
def test_collision(u):
 k,o=u;report(o)
 with pytest.raises(Rejected):report(o,cats=('inspect',))
def test_atomic_bad_route(u):
 k,o=u;a=k.anchor()
 with pytest.raises(Rejected):report(o,cats=('inspect','fake'))
 assert k.anchor()==a and not o.inbox('maintenance','c')
def test_role(u):
 k,o=u
 with pytest.raises(Rejected):o.report('tourism','r','1',['inspect'],'pool',0)
def test_dependencies(u):
 k,o=u;report(o);[(t,r)]=o.offer('c',0);assert o._job(t)['category']=='inspect';assert not o.offer('c',1);o.accept('maintenance','c',t,1);o.close('maintenance','r',t,'check',3);[(t2,r2)]=o.offer('c',3);assert o._job(t2)['category']=='restore';assert r==r2 and k.verify()
def test_double_book(u):
 k,o=u;report(o);report(o,'2');assert len(o.offer('c',0))==1 and o.offer('c',0)==[]
def test_priority(u):
 k,o=u;o.report('maintenance','c','1',['routine'],'x',0);o.report('maintenance','c','2',['urgent'],'x',1);[(t,r)]=o.offer('c',1);assert o._job(t)['category']=='urgent'
def test_fifo(u):
 k,o=u;o.report('maintenance','c','1',['routine'],'x',0);o.report('maintenance','c','2',['urgent'],'x',1);[(t,r)]=o.offer('c',1,strategy='fifo');assert o._job(t)['category']=='routine'
def test_future(u):
 k,o=u;report(o,now=10);assert not o.offer('c',9)
def test_cross_scope(u):
 k,o=u;report(o);[(t,r)]=o.offer('c',0)
 with pytest.raises(Rejected):o.accept('tourism','c',t,0)
def test_close_requires_accept(u):
 k,o=u;report(o);[(t,r)]=o.offer('c',0)
 with pytest.raises(Rejected):o.close('maintenance','r',t,'x',0)
def test_independent_close(u):
 k,o=u;report(o);[(t,r)]=o.offer('c',0);o.accept('maintenance','c',t,0)
 with pytest.raises(Rejected):o.close('maintenance','c',t,'x',1)
def test_evidence(u):
 k,o=u;report(o);[(t,r)]=o.offer('c',0);o.accept('maintenance','c',t,0)
 with pytest.raises(Rejected):o.close('maintenance','r',t,' ',1)
def test_time(u):
 k,o=u;report(o);[(t,r)]=o.offer('c',10)
 with pytest.raises(Rejected):o.accept('maintenance','c',t,9)
def test_overdue_once(u):
 k,o=u;report(o);assert not o.overdue('c',30);assert len(o.overdue('c',31))==1 and not o.overdue('c',31)
def test_overview(u):
 k,o=u;report(o);assert o.overview('d',['tourism','maintenance'],0)['maintenance']['states']=={'queued':1}
 with pytest.raises(Rejected):o.overview('c',['maintenance'],0)
def test_privacy(u):
 k,o=u;report(o);x=o.inbox('maintenance','r')[0];assert not {'site','external','incident','src','body'}&set(x)
def test_policy_change(u):
 k,o=u
 with pytest.raises(Rejected):UrbanOps(k,ROUTES,{})
def test_reopen(tmp_path):
 k,o=setup(path=str(tmp_path/'db'));report(o);o.offer('c',0);anchor=k.anchor();k.db.close();k=Kernel(str(tmp_path/'db'));o=UrbanOps(k,ROUTES,RES);assert not o.offer('c',1) and k.verify(anchor)
def test_prediction_integration():
 s=make(101,'energy');from dataclasses import replace
 s=replace(s,org='maintenance');f=fit(s);routes={**ROUTES,('maintenance','prediction_weekly_capacity_or_budget'):('maintenance','tech',4,60)}
 k,o=setup(routes);p=PredictionOps(k,{(s.org,s.site,s.metric):{'unit':s.unit,'owner':'r','weekly_limit':1}});ids=p.publish(s.org,'c',s,f,210,0);assert len(ids)==1;i=o.from_prediction(s.org,'c',ids[0],0);assert o.from_prediction(s.org,'c',ids[0],0)==i;assert len(o.offer('c',0))==1 and k.verify()
def test_prediction_wrong_scope():
 k,o=setup();k.db.execute('CREATE TABLE prediction_tasks(org,id,state,body,kind,site)');k.db.commit()
 with pytest.raises(Rejected):o.from_prediction('tourism','c','fake',0)
def test_evidence_integration():
 from discovery import run
 from cityops import CityOps
 from pathlib import Path
 cases=run(Path('fixtures_v07/1731/input'))['cases'];c=cases[0];src=c['records'][0]['org'];k=Kernel();spec=json.load(open('nyirbator.json'))
 for org in {src,'dispatch','maintenance'}:
  k.install(org,spec);k.actor(org,'c','coordinator');k.actor(org,'r','reviewer')
 city=CityOps(k);tid=city.ingest(src,'c',[c],0)[0];reason=city._task(src,tid)['reason'];o=UrbanOps(k,{(src,'evidence_'+reason):('maintenance','tech',3,60)},{'van':('maintenance',{'tech'},{'maintenance'})});i=o.from_evidence(src,'c',tid,0);assert o.from_evidence(src,'c',tid,0)==i and len(o.offer('c',0))==1 and k.verify()
def test_reserved_source(u):
 k,o=u
 with pytest.raises(Rejected):o.report('tourism','c','prediction:x',['inspect'],'pool',0)
def test_detail(u):
 k,o=u;report(o);t=o.inbox('maintenance','r')[0]['id'];assert o.detail('maintenance','r',t)['site'] is None
 with pytest.raises(Rejected):o.detail('tourism','r',t)
def test_stale_evidence_withdraw():
 k,o=setup({**ROUTES,('tourism','evidence_conflict'):('maintenance','tech',4,60)})
 k.db.execute('CREATE TABLE city_reviews(org,id,state,reason)');k.db.execute("INSERT INTO city_reviews VALUES('tourism','x','open','conflict')");k.db.commit();o.from_evidence('tourism','c','x',0);[(t,r)]=o.offer('c',0);k.db.execute("UPDATE city_reviews SET state='superseded'");k.db.commit()
 with pytest.raises(Rejected):o.accept('maintenance','c',t,1)
 assert o.withdraw_stale('c',1)==[t] and o.withdraw_stale('c',1)==[] and not o.overdue('c',100);assert k.verify()
def test_no_stale_offer():
 k,o=setup({**ROUTES,('tourism','evidence_conflict'):('maintenance','tech',4,60)})
 k.db.execute('CREATE TABLE city_reviews(org,id,state,reason)');k.db.execute("INSERT INTO city_reviews VALUES('tourism','x','open','conflict')");k.db.commit();o.from_evidence('tourism','c','x',0);k.db.execute("UPDATE city_reviews SET state='superseded'");k.db.commit();assert not o.offer('c',1)
def test_shared_site_allowlist():
 k=Kernel();spec=json.load(open('nyirbator.json'))
 for org in ('dispatch','tourism','maintenance'):
  k.install(org,spec);k.actor(org,'c','coordinator');k.actor(org,'r','reviewer')
 o=UrbanOps(k,ROUTES,RES,shared_sites=[('tourism','maintenance','pool')]);report(o);t=o.inbox('maintenance','r')[0]['id'];assert o.detail('maintenance','r',t)['site']=='pool';o.report('tourism','c','2',['inspect'],'private',0);assert sorted([o.detail('maintenance','r',x['id'])['site'] or '' for x in o.inbox('maintenance','r')])==['','pool']
