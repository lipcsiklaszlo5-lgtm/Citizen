import pytest,json
from optimization import plan
from citizen import Kernel,Rejected
from urban import UrbanOps
from test_urban import ROUTES,RES

def make(est=None):
 k=Kernel();spec=json.load(open('nyirbator.json'))
 for org in ('dispatch','tourism','maintenance'):
  k.install(org,spec)
  for a,r in [('c','coordinator'),('r','reviewer')]:k.actor(org,a,r)
 return k,UrbanOps(k,ROUTES,RES,duration_estimates=est if est is not None else {c:10 for _,c in ROUTES})
def job(t,d=30,p=1,org='maintenance',skill='tech'):
 return dict(id=t,due=d,priority=p,created=0,org=org,skill=skill,category='work')
def pure(js,occ=None,deps=None):return plan(js,RES,occ or {},deps or {},{'work':10},0)
def test_determinism():
 js=[job('a'),job('b',20,5),job('c',15)];assert pure(js)==pure(js[::-1])
def test_urgent_guard():
 _,s=pure([job('a'),job('b',20,5),job('c',15)]);assert s['predicted_urgent_late']<=s['priority_predicted_urgent_late']
def test_dependency():
 out,_=pure([job('a'),job('b',5,5)],deps={'b':['a']});assert out==[('a','van')]
def test_missing_dependency():
 out,s=pure([job('a'),job('b')],deps={'a':['missing'],'b':['a']});assert not out and s['blocked']==2
def test_unqualified():
 out,s=pure([job('a',org='finance'),job('b',skill='other')]);assert not out and s['blocked']==2
def test_occupied():
 assert not pure([job('a')],{'van':('active',20)})[0]
def test_cycle():
 assert not pure([job('a'),job('b')],deps={'a':['b'],'b':['a']})[0]
def test_empty():assert pure([])[0]==[]
def test_integrated_lifecycle():
 k,o=make();o.report('tourism','c','1',['inspect','restore'],'pool',0);[(t,r)]=o.offer('c',0,strategy='optimized');assert o._job(t)['category']=='inspect';assert not o.offer('c',1,strategy='optimized');o.accept('maintenance','c',t,1);o.close('maintenance','r',t,'checked',10);[(t2,r2)]=o.offer('c',10,strategy='optimized');assert o._job(t2)['category']=='restore' and k.verify()
def test_missing_estimate_atomic():
 k,o=make({});o.report('tourism','c','1',['inspect'],'pool',0);a=k.anchor()
 with pytest.raises(Rejected):o.offer('c',0,strategy='optimized')
 assert k.anchor()==a and o.inbox('maintenance','c')[0]['state']=='queued'
def test_role():
 k,o=make();o.report('tourism','c','1',['inspect'],'pool',0)
 with pytest.raises(Rejected):o.offer('r',0,strategy='optimized')
def test_config_pinned():
 k,o=make()
 with pytest.raises(Rejected):UrbanOps(k,ROUTES,RES,duration_estimates={'inspect':1})
def test_bad_estimate():
 with pytest.raises(Rejected):make({'inspect':0})
def test_future():
 k,o=make();o.report('tourism','c','1',['inspect'],'pool',10);assert not o.offer('c',9,strategy='optimized')
def test_safety_gate(monkeypatch):
 k,o=make();o.report('tourism','c','1',['inspect','restore'],'pool',0);a=k.anchor();tid=o.inbox('tourism','c')[0]['id'];monkeypatch.setattr('optimization.plan',lambda *a: ([(tid,'van')],{}))
 with pytest.raises(Rejected):o.offer('c',0,strategy='optimized')
 assert k.anchor()==a
