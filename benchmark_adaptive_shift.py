"""Pure policy holdout: four synthetic observations, fifth drawn afterward.
Tests observable shifts, not the integrated planner or actual causal effects.
All historical results positive, no adverse safety gate evaluated here.
"""
import json, random
from collections import Counter
from continuous import adaptive_policy,policy

REGIMES={
 'observed_improvement':((140,155),(230,245),(230,245)),
 'observed_deterioration':((230,245),(140,155),(140,155)),
 'stable':((175,200),(175,200),(175,200)),
 'transient_latest':((175,200),(175,200),(175,200)),
 'unseen_shift':((230,245),(230,245),(140,155)),
}
def run(seed=82722,n=200):
 rng=random.Random(seed);out={}
 for name,(early,recent,future) in REGIMES.items():
  c=Counter()
  for i in range(n):
   gs=[rng.randint(*early) for _ in range(2)]+[rng.randint(*recent) for _ in range(2)]
   if name=='transient_latest':gs[-1]=rng.randint(135,145)
   samples=[dict(observed_gross=g,expected_gross=250,actual_cost=120,expected_cost=100) for g in gs]
   a=adaptive_policy(samples);b=policy(samples)
   truth=rng.randint(*future)-120
   c['shift_'+a['shift']]+=1
   for tag,p in [('base',dict(savings_bp=10000,cost_bp=10000)),('worst',b),('adaptive',a)]:
    est=250*p['savings_bp']//10000-(100*p['cost_bp']+9999)//10000
    c[tag+'_abs_net_error']+=abs(est-truth)
  out[name]=dict(c)
 return dict(synthetic=True,seed=seed,scenarios_per_regime=n,regimes=out)
if __name__=='__main__':print(json.dumps(run(),indent=2))
