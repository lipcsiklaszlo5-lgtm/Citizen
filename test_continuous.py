import copy, pytest
from continuous import ContinuousOps, policy, next_period
from strategic import StrategicOps
from citizen import Rejected
from test_analyst import add,O
from test_economic import option
from nyirbator_security import demo

CTX='same energy intervention v1 / synthetic comparable conditions'
def setup():
 k,u,*_=demo(contract_review=True);s=StrategicOps(u);return k,u,s,ContinuousOps(u)
def assumptions():return {'stress_pct':10,'future_budgets':[15000,15000],'capacity':[10,10],'options':[option(cost=100,savings=250,stress=200)],'basis':'synthetic planning assumptions'}
def base(s,p,t):
 add(s.a,[('operating_cost','HUF',10000),('energy_cost','HUF',2000),('maintenance_cost','HUF',1000)],next_period(p,-1),now=t)
 add(s.a,[('operating_cost','HUF',11000),('energy_cost','HUF',2500),('maintenance_cost','HUF',1000),('operating_budget','HUF',15000),('receivables','HUF',1000000)],p,now=t)
def ready(k,u,s,p,t):
 base(s,p,t);rid,d=s.propose(O,'c',p,assumptions(),t+1);iid=s.approve_review(O,'r',rid,t+2)
 for tid,_ in u.offer('c',t+2):
  j=u._job(tid);u.accept(j['org'],'c',tid,t+2);u.close(j['org'],'r',tid,'review finished, not implementation',t+3)
 return rid

def trial(k,u,s,c,p,t,gross=150,cost=120,service=True,context=CTX):
 rid=ready(k,u,s,p,t);tid=c.register(O,'c',rid,context,cost,'synthetic implementation assertion',t+4,comparison_huf=2500,comparison_evidence='synthetic comparable baseline')
 add(s.a,[('energy_cost','HUF',2500-gross)],next_period(p,2),now=t+5)
 b=c.confirm(O,'r',tid,2500,'synthetic comparable baseline',service,t+6);return tid,b

def train(k,u,s,c,values=(150,175,200),cost=120,service=True):
 for i,(p,g) in enumerate(zip(['2025-01','2025-05','2025-09'],values)):
  trial(k,u,s,c,p,i*20+1,g,cost,service)

def prep(c,t=100,period='2026-01',context=CTX):return c.prepare(O,'c',period,assumptions(),{'efficiency':context},t)

def test_outcome():
 k,u,s,c=setup();_,b=trial(k,u,s,c,'2025-01',1);assert b['observed_gross']==150 and b['observed_net']==30 and b['causal_claim'] is False;assert k.verify()
def test_review_not_execution():
 k,u,s,c=setup();rid=ready(k,u,s,'2025-01',1);assert not u.db.execute('SELECT count(*) FROM continuous_trials').fetchone()[0]
def test_no_review():
 k,u,s,c=setup();base(s,'2025-01',1);rid,_=s.propose(O,'c','2025-01',assumptions(),2);pytest.raises(Rejected,c.register,O,'c',rid,CTX,120,'evidence',3,comparison_huf=2500,comparison_evidence='baseline')
def test_no_outcome_yet():
 k,u,s,c=setup();rid=ready(k,u,s,'2025-01',1);tid=c.register(O,'c',rid,CTX,120,'evidence',5,comparison_huf=2500,comparison_evidence='baseline');pytest.raises(Rejected,c.confirm,O,'r',tid,2500,'baseline',True,6)
def test_retrospective_rejected():
 k,u,s,c=setup();rid=ready(k,u,s,'2025-01',1);add(s.a,[('energy_cost','HUF',2300)],'2025-03',now=5);pytest.raises(Rejected,c.register,O,'c',rid,CTX,120,'evidence',6,comparison_huf=2500,comparison_evidence='baseline')
def test_sample_minimum():
 k,u,s,c=setup();trial(k,u,s,c,'2025-01',1);a=prep(c);assert a['options']==assumptions()['options'] and a['learning']['reports'][0]['state']=='insufficient_evidence'
def test_calibration():
 k,u,s,c=setup();train(k,u,s,c);a=prep(c);o=a['options'][0];assert o['savings']=={'normal':[0,150],'stress':[0,120]} and o['cost']==[120,0];assert k.verify()
def test_context_isolation():
 k,u,s,c=setup();train(k,u,s,c);assert prep(c,context='other version')['learning']['reports'][0]['state']=='insufficient_evidence'
def test_org_isolation():
 k,u,s,c=setup();train(k,u,s,c);o,r=c.calibrate('maintenance','c','2026-01',assumptions()['options'],{'efficiency':CTX},100);assert r[0]['samples']==[]
def test_future_excluded():
 k,u,s,c=setup();train(k,u,s,c);assert len(prep(c,period='2025-08')['learning']['reports'][0]['samples'])==2
def test_expiry():
 k,u,s,c=setup();train(k,u,s,c);assert prep(c,period='2027-01')['learning']['reports'][0]['samples']==[]
def test_adverse_blocks_even_one():
 k,u,s,c=setup();trial(k,u,s,c,'2025-01',1,-10);assert not prep(c)['options'][0]['approved_candidate']
def test_service_degradation():
 k,u,s,c=setup();trial(k,u,s,c,'2025-01',1,service=False);assert not prep(c)['options'][0]['approved_candidate']
def test_conflicting_outcome_blocks():
 k,u,s,c=setup();train(k,u,s,c);add(s.a,[('energy_cost','HUF',999)],'2025-03',now=90);a=prep(c);assert a['learning']['reports'][0]['state']=='blocked_evidence' and not a['options'][0]['approved_candidate']
def test_retry_confirmation():
 k,u,s,c=setup();tid,b=trial(k,u,s,c,'2025-01',1);assert c.confirm(O,'r',tid,2500,'synthetic comparable baseline',True,8)==b;assert k.verify()
def test_conflicting_retry():
 k,u,s,c=setup();tid,b=trial(k,u,s,c,'2025-01',1);pytest.raises(Rejected,c.confirm,O,'r',tid,2600,'different',True,8)
def test_wrong_role():
 k,u,s,c=setup();tid,b=trial(k,u,s,c,'2025-01',1);pytest.raises(Rejected,c.confirm,O,'c',tid,2500,'baseline',True,8)
def test_actual_cost_never_reduced():
 assert policy([dict(observed_gross=500,expected_gross=250,actual_cost=80,expected_cost=100)]*3)=={'state':'calibrated','savings_bp':10000,'cost_bp':10000}
def test_strategic_integration():
 k,u,s,c=setup();train(k,u,s,c,cost=130);base(s,'2026-01',100);a=prep(c);rid,d=s.propose(O,'c','2026-01',a,101);assert d['model']['options'][0]['cost']==[130,0];assert d['plan']['result']['selected']==[];assert s.approve_review(O,'r',rid,102);assert k.verify()
def test_stale_learning():
 k,u,s,c=setup();train(k,u,s,c);base(s,'2026-01',100);rid,d=s.propose(O,'c','2026-01',prep(c),101);add(s.a,[('energy_cost','HUF',999)],'2025-03',now=102);pytest.raises(Rejected,s.approve_review,O,'r',rid,103)
def test_forged_learning():
 k,u,s,c=setup();train(k,u,s,c);base(s,'2026-01',100);a=prep(c);a['options'][0]['cost']=[1,0];pytest.raises(Rejected,s.propose,O,'c','2026-01',a,101)
def test_tampered_outcome():
 k,u,s,c=setup();tid,_=trial(k,u,s,c,'2025-01',1);u.db.execute("UPDATE continuous_trials SET outcome='{}' WHERE id=?",(tid,));u.db.commit();pytest.raises(Rejected,prep,c)

def test_comparison_locked():
 k,u,s,c=setup();rid=ready(k,u,s,'2025-01',1);tid=c.register(O,'c',rid,CTX,120,'evidence',5,comparison_huf=2500,comparison_evidence='baseline');add(s.a,[('energy_cost','HUF',2300)],'2025-03',now=6);pytest.raises(Rejected,c.confirm,O,'r',tid,3000,'new baseline',True,7);assert c.confirm(O,'r',tid,2500,'baseline',True,7)['observed_gross']==200

def test_negative_net_blocks():
 k,u,s,c=setup();trial(k,u,s,c,'2025-01',1,100,120);assert not prep(c)['options'][0]['approved_candidate']

def finish_learned(k,u,s,c,rid,t,gross,cost):
 iid=s.approve_review(O,'r',rid,t)
 for tid,_ in u.offer('c',t):
  j=u._job(tid);u.accept(j['org'],'c',tid,t);u.close(j['org'],'r',tid,'synthetic review complete',t+1)
 tid=c.register(O,'c',rid,CTX,cost,'synthetic separate implementation assertion',t+2,comparison_huf=2500,comparison_evidence='preregistered comparator')
 add(s.a,[('energy_cost','HUF',2500-gross)],'2026-03',now=t+3)
 c.confirm(O,'r',tid,2500,'preregistered comparator',True,t+4);return tid

def test_first_confirmed_loss_blocks_repeat():
 k,u,s,c=setup();train(k,u,s,c,values=(240,245,250),cost=105);base(s,'2026-01',100);rid,d=s.propose(O,'c','2026-01',prep(c),101);assert d['plan']['result']['selected']==['efficiency'];tid=finish_learned(k,u,s,c,rid,102,100,150);r,b=c._trial(O,tid);assert r['expected_gross']==250 and r['expected_cost']==100 and b['observed_net']==-50;assert not prep(c,period='2026-05',t=110)['options'][0]['approved_candidate'];assert k.verify()

def test_backdated_confirmation_read():
 k,u,s,c=setup();tid,_=trial(k,u,s,c,'2025-01',1);pytest.raises(Rejected,c.confirm,O,'r',tid,2500,'synthetic comparable baseline',True,6)
