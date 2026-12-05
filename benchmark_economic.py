import json, random,time,sys
from itertools import combinations
from economic import plan,evaluate,verify
from test_economic import option,model

def run(seed=1809,n=120):
 rng=random.Random(seed);stats={}; start=time.perf_counter()
 for load in ('normal','tight','impossible'):
  a={'cases':0,'nominal_stress_budget_violations':0,'robust_stress_budget_violations':0,'nominal_feasible':0,'robust_feasible':0,'robust_no_feasible':0,'paired_feasible':0,'nominal_worst_net_on_pairs':0,'robust_worst_net_on_pairs':0,'evaluated':0,'nominal_unsafe_selected':0,'robust_unsafe_selected':0,'robust_interventions':0}
  for j in range(n):
   m=model();m['protected']={'normal':[8000,8000],'stress':[8000,8000]};m['capacity']=[rng.randint(4,12),10]
   m['flexible']={'normal':{'energy':[2000,2000],'maintenance':[1500,1500]},'stress':{'energy':[2600,2600],'maintenance':[1700,1700]}}
   slack=rng.randint(800,1800) if load=='normal' else rng.randint(0,600) if load=='tight' else -rng.randint(1,600)
   m['budgets']=[12300+slack,12300+rng.randint(-250,600)]
   m['options']=[option(str(i),bucket=rng.choice(['energy','maintenance']),cost=rng.randint(100,650),hours=rng.randint(1,6),savings=(sv:=rng.randint(250,1100)),stress=rng.randint(0,sv),group='alternative' if i in (0,1) else '',approved=i!=5,safe=i!=6) for i in range(7)]
   # Nominal comparator: same candidate space and safeguards, but ignores the stress scenario.
   nominal=json.loads(json.dumps(m));nominal['protected']['stress']=nominal['protected']['normal'];nominal['flexible']['stress']=nominal['flexible']['normal']
   for o in nominal['options']:o['savings']['stress']=o['savings']['normal']
   np=plan(nominal);rp=plan(m);a['cases']+=1;a['evaluated']+=rp['evaluated']
   if np['status']=='review_candidate':
    a['nominal_feasible']+=1;nr=evaluate(m,np['result']['selected']);a['nominal_stress_budget_violations']+=any(nr['deficits']['stress']);a['nominal_unsafe_selected']+=('service_or_policy' in nr['issues'])
   if rp['status']=='review_candidate':
    verify(m,rp);a['robust_feasible']+=1;rr=rp['result'];a['robust_stress_budget_violations']+=any(rr['deficits']['stress']);a['robust_unsafe_selected']+=('service_or_policy' in rr['issues']);a['robust_interventions']+=len(rr['selected'])
    if np['status']=='review_candidate' and not nr['issues']:
     a['paired_feasible']+=1;a['nominal_worst_net_on_pairs']+=min(nr['net_savings'].values());a['robust_worst_net_on_pairs']+=min(rr['net_savings'].values())
   else:a['robust_no_feasible']+=1
  stats[load]=a
 return {'seed':seed,'synthetic':True,'stats':stats,'elapsed_seconds':round(time.perf_counter()-start,3),'llm_calls':0}
if __name__=='__main__':print(json.dumps(run(int(sys.argv[1]) if len(sys.argv)>1 else 1809),indent=2))
