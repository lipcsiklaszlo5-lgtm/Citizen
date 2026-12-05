import copy, pytest
from citizen import Rejected
from economic import plan,verify,evaluate,EconomicOps
from test_contract_ops import setup,add,invoice,C,P
from facility import FacilityOps

def option(id='efficiency',bucket='energy',cost=100,hours=2,savings=250,stress=200,group='',approved=True,safe=True):
 return dict(id=id,bucket=bucket,cost=[cost,0],hours=[hours,0],savings={'normal':[0,savings],'stress':[0,stress]},group=group,approved_candidate=approved,service_unchanged=safe)
def model():
 return dict(mode='sandbox',budgets=[13000,13000],capacity=[10,10],protected={'normal':[8000,8000],'stress':[8000,8000]},flexible={'normal':{'energy':[2000,2000],'maintenance':[1000,1000]},'stress':{'energy':[2500,2500],'maintenance':[1000,1000]}},options=[option()],receivables=16000000)

def test_select():
 m=model();p=plan(m);assert p['result']['selected']==['efficiency'] and verify(m,p) and not p['payment_authorized']
def test_baseline():
 m=model();m['options']=[];assert plan(m)['result']['selected']==[]
def test_costly():
 m=model();m['options']=[option(cost=500)];assert plan(m)['result']['selected']==[]
def test_no_feasible():
 m=model();m['budgets']=[500,500];p=plan(m);assert p['status']=='no_feasible_plan' and p['result']['deficits']['stress']==[11000,11000]
def test_no_receivables_as_cash():
 m=model();m['budgets']=[10000,13000];m['receivables']=10**12;assert plan(m)['status']=='no_feasible_plan'
@pytest.mark.parametrize('safe,approved',[(False,True),(True,False),(False,False)])
def test_protected(safe,approved):
 m=model();m['options']=[option(safe=safe,approved=approved)];assert plan(m)['result']['selected']==[]
def test_exclusive():
 m=model();m['options']=[option('a',group='x'),option('b',group='x')];assert len(plan(m)['result']['selected'])==1

def test_capacity():
 m=model();m['options']=[option(hours=11)];assert plan(m)['result']['selected']==[]
def test_savings_cap():
 m=model();m['options']=[option('a',savings=1800,stress=1800),option('b',savings=1800,stress=1800)];assert len(plan(m)['result']['selected'])==1

def test_stress_budget():
 m=model();m['budgets'][0]=11550;assert plan(m)['result']['selected']==[]
def test_stale():
 m=model();p=plan(m);m['budgets'][0]+=1;pytest.raises(Rejected,verify,m,p)
def test_tampered():
 m=model();p=plan(m);p['result']['cost']['normal'][0]-=1;pytest.raises(Rejected,verify,m,p)
def test_payment():
 m=model();p=plan(m);p['payment_authorized']=True;pytest.raises(Rejected,verify,m,p)
@pytest.mark.parametrize('v',[-1,True,0.5])
def test_invalid_budget(v):
 m=model();m['budgets'][0]=v;pytest.raises(Rejected,plan,m)
def test_early_savings():
 m=model();m['options'][0]['savings']['normal'][0]=100;pytest.raises(Rejected,plan,m)
def test_scope():
 k,u,x,c=setup();e=EconomicOps(u);pytest.raises(Rejected,e.contract_snapshot,P,'c',['demo'],62)
def test_reserve_and_review():
 k,u,x,c=setup();add(c);invoice(c,60,3600);e=EconomicOps(u);s=e.contract_snapshot(C,'c',['demo'],62);assert s[0]['reserve_huf']==7200 and s[0]['review_required'];m=model();p=plan(m);iid=e.review(C,'c',m,p,['demo'],s,63);assert e.review(C,'c',m,p,['demo'],s,63)==iid and k.verify();assert u.db.execute('SELECT count(*) FROM economic_reviews').fetchone()[0]==1

def test_reserve_insufficient():
 k,u,x,c=setup();e=EconomicOps(u);s=e.contract_snapshot(C,'c',['demo'],62);m=model();m['protected']={'normal':[1,1],'stress':[1,1]};pytest.raises(Rejected,e.review,C,'c',m,plan(m),['demo'],s,63)
def test_invoice_changes_snapshot():
 k,u,x,c=setup();e=EconomicOps(u);s=e.contract_snapshot(C,'c',['demo'],62);invoice(c,0,0);m=model();pytest.raises(Rejected,e.review,C,'c',m,plan(m),['demo'],s,63)
def test_invoice_high_reserve():
 k,u,x,c=setup();invoice(c,0,9000);assert EconomicOps(u).contract_snapshot(C,'c',['demo'],62)[0]['reserve_huf']==9000

def test_meter_snapshot():
 k,u,x,c=setup();f=FacilityOps(u,{(C,'m'):('synthetic','kWh',10,10000,10)},{});e=EconomicOps(u)
 for i,v in enumerate([0,10,30,60,100]):f.record(C,'c','m',i,v,'test',i*10080)
 r=e.meter_snapshot(f,C,'c','m',4,40320);assert r['normal_week_huf']==200 and r['stress_week_huf']==400

def test_meter_gap():
 k,u,x,c=setup();f=FacilityOps(u,{(C,'m'):('synthetic','kWh',10,10000,10)},{});e=EconomicOps(u);pytest.raises(Rejected,e.meter_snapshot,f,C,'c','m',4,40320)

def test_omitted_contract():
 k,u,x,c=setup();e=EconomicOps(u);m=model();pytest.raises(Rejected,e.review,C,'c',m,plan(m),[],[],62)
def test_meter_review_bound():
 k,u,x,c=setup();f=FacilityOps(u,{(C,'m'):('synthetic','kWh',10,10000,10)},{});e=EconomicOps(u)
 for i,v in enumerate([0,10,30,60,100]):f.record(C,'c','m',i,v,'test',i*10080)
 m=model();s=e.contract_snapshot(C,'c',['demo'],40320);r=e.meter_snapshot(f,C,'c','m',4,40320);q=[{'snapshot':r,'week':4,'bucket':'energy'}];assert e.review(C,'c',m,plan(m),['demo'],s,40320,facility=f,meters=q);assert k.verify()
def test_meter_underfunded():
 k,u,x,c=setup();f=FacilityOps(u,{(C,'m'):('synthetic','kWh',1000,10000,10)},{});e=EconomicOps(u)
 for i,v in enumerate([0,10,30,60,100]):f.record(C,'c','m',i,v,'test',i*10080)
 m=model();s=e.contract_snapshot(C,'c',['demo'],40320);r=e.meter_snapshot(f,C,'c','m',4,40320);pytest.raises(Rejected,e.review,C,'c',m,plan(m),['demo'],s,40320,facility=f,meters=[{'snapshot':r,'week':4,'bucket':'energy'}])

def test_late_implementation():
 m=model();m['options'][0]['hours'][1]=1;pytest.raises(Rejected,plan,m)
def test_stale_meter():
 k,u,x,c=setup();f=FacilityOps(u,{(C,'m'):('synthetic','kWh',10,10000,10)},{});e=EconomicOps(u)
 for i,v in enumerate([0,10,30,60,100,150]):f.record(C,'c','m',i,v,'test',i*10080)
 pytest.raises(Rejected,e.meter_snapshot,f,C,'c','m',4,50400)
