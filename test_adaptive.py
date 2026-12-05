import copy, pytest
from continuous import adaptive_policy,policy
from citizen import Rejected
from test_continuous import setup,train,base,assumptions,O,CTX,trial,finish_learned
from test_analyst import add

def samples(gs,cs=None):
 return [dict(observed_gross=g,expected_gross=250,actual_cost=c,expected_cost=100) for g,c in zip(gs,cs or [120]*len(gs))]

def prep(c,period='2026-01',now=100):
 return c.prepare(O,'c',period,assumptions(),{'efficiency':CTX},now,method='adaptive_v2')

def test_minimum():assert adaptive_policy(samples([100,200]))['state']=='insufficient_evidence'
def test_boundaries():
 p=adaptive_policy(samples([500]*3,[20]*3));assert p['savings_bp']==p['cost_bp']==10000

def test_recency():
 assert adaptive_policy(samples([150,180,240]))['savings_bp']>adaptive_policy(samples([240,180,150]))['savings_bp']
def test_robust_vs_old():
 s=samples([140,165,175]);assert adaptive_policy(s)['savings_bp']>policy(s)['savings_bp']
@pytest.mark.parametrize('gs,cs,expected', [([140,145,240,245],[120]*4,'improving'),([240,245,140,145],[120]*4,'deteriorating'),([240]*4,[100,105,130,135],'deteriorating'),([140,145,240,245],[100,105,130,135],'mixed'),([180,190,195,185],[120]*4,'none')])
def test_shift(gs,cs,expected):assert adaptive_policy(samples(gs,cs))['shift']==expected

def test_deterioration_reacts():
 s=samples([240,245,140,145]);p=adaptive_policy(s);assert p['savings_bp']<6000

def test_actual_integration():
 k,u,s,c=setup();train(k,u,s,c,values=(140,165,175));base(s,'2026-01',100);a=prep(c);rid,d=s.propose(O,'c','2026-01',a,101);assert d['plan']['result']['selected']==['efficiency'];assert s.approve_review(O,'r',rid,102);assert k.verify()
def test_adverse_gate():
 k,u,s,c=setup();trial(k,u,s,c,'2025-01',1,100,120);assert not prep(c)['options'][0]['approved_candidate']
def test_service_gate():
 k,u,s,c=setup();trial(k,u,s,c,'2025-01',1,service=False);assert not prep(c)['options'][0]['approved_candidate']
def test_conflict_gate():
 k,u,s,c=setup();train(k,u,s,c);add(s.a,[('energy_cost','HUF',999)],'2025-03',now=90);assert not prep(c)['options'][0]['approved_candidate']
def test_future_excluded():
 k,u,s,c=setup();train(k,u,s,c);assert len(prep(c,period='2025-08')['learning']['reports'][0]['samples'])==2
def test_context_isolation():
 k,u,s,c=setup();train(k,u,s,c);a=c.prepare(O,'c','2026-01',assumptions(),{'efficiency':'other'},100,method='adaptive_v2');assert a['learning']['reports'][0]['samples']==[]
def test_unknown_policy():
 k,u,s,c=setup();pytest.raises(Rejected,c.prepare,O,'c','2026-01',assumptions(),{'efficiency':CTX},100,method='unknown')
def test_forged_method():
 k,u,s,c=setup();train(k,u,s,c);base(s,'2026-01',100);a=prep(c);a['learning']['method']='worst_v1';pytest.raises(Rejected,s.propose,O,'c','2026-01',a,101)
def test_stale_rejected():
 k,u,s,c=setup();train(k,u,s,c);base(s,'2026-01',100);rid,d=s.propose(O,'c','2026-01',prep(c),101);add(s.a,[('energy_cost','HUF',999)],'2025-03',now=102);pytest.raises(Rejected,s.approve_review,O,'r',rid,103)
def test_after_first_loss():
 k,u,s,c=setup();train(k,u,s,c,values=(240,245,250),cost=105);base(s,'2026-01',100);rid,d=s.propose(O,'c','2026-01',prep(c),101);assert d['plan']['result']['selected'];finish_learned(k,u,s,c,rid,102,100,150);assert not prep(c,period='2026-05',now=110)['options'][0]['approved_candidate'];assert k.verify()

def test_four_confirmed_outcomes_shift():
 k,u,s,c=setup()
 for i,(p,g) in enumerate(zip(['2025-01','2025-05','2025-09','2026-01'],[240,245,140,145])):
  trial(k,u,s,c,p,i*20+1,g,120)
 a=prep(c,period='2026-03',now=100);r=a['learning']['reports'][0]
 assert len(r['samples'])==4 and r['shift']=='deteriorating' and r['savings_bp']<6000;assert k.verify()

def test_two_old_samples_age_out():
 k,u,s,c=setup()
 for i,(p,g) in enumerate(zip(['2025-01','2025-05','2025-09','2026-01'],[240,245,140,145])):trial(k,u,s,c,p,i*20+1,g,120)
 a=prep(c,period='2026-08',now=100);assert len(a['learning']['reports'][0]['samples'])==2 and a['learning']['reports'][0]['shift']=='insufficient_evidence'
