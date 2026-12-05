import copy, pytest
from strategic import StrategicOps, independent_check
from citizen import Rejected,digest
from economic import plan
from test_analyst import add,P,O
from nyirbator_security import demo
from contract_ops import ContractOps
from test_economic import option

def setup(budget=15000, stress=10):
 k,u,*_=demo(contract_review=True);s=StrategicOps(u)
 add(s.a,[('operating_cost','HUF',10000),('energy_cost','HUF',2000),('maintenance_cost','HUF',1000)],'2026-10')
 add(s.a,[('operating_cost','HUF',11000),('energy_cost','HUF',2500),('maintenance_cost','HUF',1000),('operating_budget','HUF',budget),('receivables','HUF',1000000)])
 a={'stress_pct':stress,'future_budgets':[budget,budget],'capacity':[10,10],'options':[option(cost=100,savings=250,stress=200)],'basis':'synthetic planning assumptions'}
 return k,u,s,a

def test_bridge():
 k,u,s,a=setup();rid,d=s.propose(O,'c',P,a,2);assert digest(d)==rid and d['plan']['result']['selected']==['efficiency'];assert d['model']['protected']['normal']==[7500,7500];assert d['input_status']=='unverified_import';assert any(f['metric']=='energy_cost' for f in d['findings'] if f['kind']=='increase_review');assert k.verify()
def test_approval_and_retry():
 k,u,s,a=setup();rid,d=s.propose(O,'c',P,a,2);assert not u.db.execute('SELECT count(*) FROM urban_jobs').fetchone()[0];iid=s.approve_review(O,'r',rid,3);assert s.approve_review(O,'r',rid,4)==iid;assert s.propose(O,'c',P,a,5)[0]==rid;assert u.db.execute('SELECT count(*) FROM urban_jobs').fetchone()[0]==1;assert k.verify()
def test_stale():
 k,u,s,a=setup();rid,d=s.propose(O,'c',P,a,2);add(s.a,[('energy_cost','HUF',3000)],now=3);pytest.raises(Rejected,s.approve_review,O,'r',rid,4);assert not u.db.execute('SELECT count(*) FROM urban_jobs').fetchone()[0]
def test_no_plan():
 k,u,s,a=setup(10000);rid,d=s.propose(O,'c',P,a,2);assert d['plan']['status']=='no_feasible_plan';pytest.raises(Rejected,s.approve_review,O,'r',rid,3)
@pytest.mark.parametrize('actor',['g1','c','d'])
def test_unauthorized_approve(actor):
 k,u,s,a=setup();rid,_=s.propose(O,'c',P,a,2);pytest.raises(Rejected,s.approve_review,O,actor,rid,3)
def test_wrong_scope():
 k,u,s,a=setup();rid,_=s.propose(O,'c',P,a,2);pytest.raises(Rejected,s.approve_review,'maintenance','r',rid,3)
def test_no_coordinator():
 k,u,s,a=setup();pytest.raises(Rejected,s.propose,O,'r',P,a,2)
def test_missing():
 k,u,s,a=setup();pytest.raises(Rejected,s.propose,O,'c','2026-12',a,2)
def test_contract_reserve():
 k,u,s,a=setup();ContractOps(u).provision({'id':'guarding','provider':'security_provider','client':O,'rate':8000,'mode':'sandbox','windows':[{'site':'demo','start':0,'end':60}]});pytest.raises(Rejected,s.propose,O,'c',P,a,2)
def test_contract_change():
 k,u,s,a=setup();rid,_=s.propose(O,'c',P,a,2);ContractOps(u).provision({'id':'guarding','provider':'security_provider','client':O,'rate':1000,'mode':'sandbox','windows':[{'site':'demo','start':0,'end':60}]});pytest.raises(Rejected,s.approve_review,O,'r',rid,3)
def test_unsafe_option():
 k,u,s,a=setup();a['options']=[option(safe=False)];_,d=s.propose(O,'c',P,a,2);assert d['plan']['result']['selected']==[]
def test_receivables():
 k,u,s,a=setup(10000);_,d=s.propose(O,'c',P,a,2);assert d['model']['receivables']==1000000 and d['plan']['status']=='no_feasible_plan'
def test_budget_cap():
 k,u,s,a=setup();a['future_budgets'][0]+=1;pytest.raises(Rejected,s.propose,O,'c',P,a,2)
def test_temporal():
 k,u,s,a=setup();rid,_=s.propose(O,'c',P,a,2);pytest.raises(Rejected,s.approve_review,O,'r',rid,1)
@pytest.mark.parametrize('field',['cost','net_savings','hours','receivables_excluded','issues'])
def test_tampered_ledger(field):
 k,u,s,a=setup();_,d=s.propose(O,'c',P,a,2);p=copy.deepcopy(d['plan']);p['result'][field]=None;pytest.raises(Rejected,independent_check,d['model'],p)
def test_tampered_proposal():
 k,u,s,a=setup();rid,_=s.propose(O,'c',P,a,2);u.db.execute("UPDATE strategic_reviews SET body='{}' WHERE id=?",(rid,));u.db.commit();pytest.raises(Rejected,s.approve_review,O,'r',rid,3)
def test_stress_check_rejects_normal_only():
 k,u,s,a=setup(11500,20);_,d=s.propose(O,'c',P,a,2);m=d['model'];n=copy.deepcopy(m);n['protected']['stress']=n['protected']['normal'];n['flexible']['stress']=n['flexible']['normal'];p=plan(n);assert p['status']=='review_candidate' and d['plan']['status']=='no_feasible_plan';p['model_hash']=digest(m);pytest.raises(Rejected,independent_check,m,p)
