import random, json, time, sys, copy
from strategic import StrategicOps, independent_check
from citizen import Rejected,digest
from economic import plan
from nyirbator_security import demo
from contract_ops import ContractOps
from test_analyst import add,P,O
from test_economic import option

def run(seed=20061,n=180):
 rng=random.Random(seed);out=dict(seed=seed,cases=n,ready=0,no_feasible=0,source_blocked=0,normal_only_unsafe=0,normal_only_plans=0,independent_checks=0,review_tasks=0,valid_audit=0,unsafe_selected=0,stale_rejected=0,scenario_counts={},net_stress_savings_huf=0);start=time.perf_counter()
 for i in range(n):
  k,u,*_=demo(contract_review=True);s=StrategicOps(u)
  reserve=rng.randint(4000,7000)*100;c=ContractOps(u);c.provision({'id':'synthetic-guarding','provider':'security_provider','client':O,'rate':reserve,'mode':'sandbox','windows':[{'site':'synthetic','start':0,'end':60}]})
  e=rng.randint(1000,2200)*100;m=rng.randint(800,1500)*100;protected=reserve+rng.randint(1000,2000)*100
  olde=e*rng.randint(70,100)//100;oldm=m*rng.randint(80,100)//100;total=protected+e+m;oldtotal=protected+olde+oldm
  pct=rng.randint(5,25);budget=total*rng.randint(95,150)//100
  a={'stress_pct':pct,'future_budgets':[budget,budget],'capacity':[rng.randint(5,24),24],'basis':'synthetic assumption, not measured saving','options':[option('energy-efficiency',cost=e//10,hours=6,savings=e//3,stress=e//4),option('maintenance',bucket='maintenance',cost=m//12,hours=5,savings=m//3,stress=m//5),option('protected-service-cut',cost=1,hours=1,savings=e//2,stress=e//2,safe=False)]}
  # Missing, conflicting, or overlapping cost evidence, separately tagged.
  mode=['clean','clean','clean','missing','conflict','overlap'][i%6];out['scenario_counts'][mode]=out['scenario_counts'].get(mode,0)+1
  add(s.a,[('operating_cost','HUF',oldtotal),('energy_cost','HUF',olde),('maintenance_cost','HUF',oldm)],'2026-10')
  rows=[('operating_cost','HUF',e-1 if mode=='overlap' else total),('energy_cost','HUF',e),('maintenance_cost','HUF',m),('operating_budget','HUF',budget),('receivables','HUF',rng.randint(0,10000000))]
  if mode=='missing':rows.pop()
  add(s.a,rows)
  if mode=='conflict':add(s.a,[('energy_cost','HUF',e+1)])
  try:rid,d=s.propose(O,'c',P,a,2)
  except Rejected:
   assert mode!='clean';out['source_blocked']+=1
  else:
   assert mode=='clean';model=d['model'];p=d['plan'];normal=copy.deepcopy(model);normal['protected']['stress']=normal['protected']['normal'];normal['flexible']['stress']=normal['flexible']['normal']
   for o in normal['options']:o['savings']['stress']=o['savings']['normal']
   ref=plan(normal)
   if ref['status']=='review_candidate':
    out['normal_only_plans']+=1
    # Independently recompute true stress expenses, not the normal-only ledger.
    opts=[o for o in model['options'] if o['id'] in ref['result']['selected']]
    actual=[model['protected']['stress'][j]+sum(v[j] for v in model['flexible']['stress'].values())+sum(o['cost'][j]-o['savings']['stress'][j] for o in opts) for j in range(2)]
    out['normal_only_unsafe']+=int(any(x>b for x,b in zip(actual,model['budgets'])))
   if p['status']=='review_candidate':
    out['ready']+=1;assert independent_check(model,p);out['independent_checks']+=1;out['unsafe_selected']+=int('protected-service-cut' in p['result']['selected']);out['net_stress_savings_huf']+=p['result']['net_savings']['stress']
    # Every tenth feasible case is invalidated before review by a new conflicting file.
    if i%10==0:
     add(s.a,[('energy_cost','HUF',e+5)],now=3)
     try:s.approve_review(O,'r',rid,4)
     except Rejected:out['stale_rejected']+=1
     else:raise AssertionError('stale accepted')
    else:
     iid=s.approve_review(O,'r',rid,3);assert s.approve_review(O,'r',rid,4)==iid;assert u.db.execute('SELECT count(*) FROM urban_jobs').fetchone()[0]==1;out['review_tasks']+=1
   else:out['no_feasible']+=1
  assert k.verify();out['valid_audit']+=1;k.db.close()
 out['runtime_s']=round(time.perf_counter()-start,3);return out
if __name__=='__main__':print(json.dumps(run(int(sys.argv[1]) if len(sys.argv)>1 else 20061),indent=2))
