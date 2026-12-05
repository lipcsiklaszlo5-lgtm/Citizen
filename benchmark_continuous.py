"""Synthetic forward test of the integrated feedback loop. No real municipal data.
Three historical intervention trials per scenario, one unseen fourth outcome.
The fourth outcome is generated only after both proposals have been computed.
"""
import json, random, time
from collections import defaultdict
from citizen import digest
from economic import plan
from test_continuous import setup,train,base,prep,assumptions,O,CTX,finish_learned

REGIMES={
 'persistent_overestimate':((140,175),(115,130),(140,175),(115,130)),
 'accurate_estimate':((235,265),(90,110),(235,265),(90,110)),
 'improving_environment':((140,175),(115,130),(240,280),(90,110)),
 'deteriorating_environment':((235,265),(90,110),(80,140),(140,175)),
}

def run(seed=2121,n=30):
 rng=random.Random(seed);started=time.perf_counter();out={}
 for name,(hist,hcost,future,fcost) in REGIMES.items():
  counts=defaultdict(int)
  for i in range(n):
   k,u,s,c=setup()
   gs=[rng.randint(*hist) for _ in range(3)];cost=rng.randint(*hcost)
   train(k,u,s,c,gs,cost=cost);base(s,'2026-01',100)
   _,baseline=s.propose(O,'c','2026-01',assumptions(),101)
   rid,learned=s.propose(O,'c','2026-01',prep(c),101)
   # Independent future sample, not passed to either planner.
   observed=rng.randint(*future);actual_cost=rng.randint(*fcost);actual_net=observed-actual_cost
   for tag,d in [('base',baseline),('learned',learned)]:
    op=d['model']['options'][0];pred=op['savings']['normal'][1]-sum(op['cost']);chosen=bool(d['plan']['result']['selected'])
    counts[tag+'_abs_net_error']+=abs(pred-actual_net);counts[tag+'_chosen']+=chosen
    counts[tag+'_lossful_choice']+=chosen and actual_net<0
    counts[tag+'_missed_profitable']+=(not chosen) and actual_net>0
    counts[tag+'_realized_net_if_followed']+=actual_net if chosen else 0
   if name=='deteriorating_environment' and learned['plan']['result']['selected'] and actual_net<0:
    finish_learned(k,u,s,c,rid,102,observed,actual_cost)
    counts['repeat_after_loss_blocked']+=not prep(c,t=110,period='2026-05')['options'][0]['approved_candidate']
   counts['audit_pass']+=k.verify();k.db.close()
  out[name]=dict(counts)
 return {'synthetic':True,'seed':seed,'scenarios_per_regime':n,'historical_trials_per_scenario':3,'regimes':out,'seconds':round(time.perf_counter()-started,3),'llm_calls':0}
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--seed',type=int,default=2121);p.add_argument('--n',type=int,default=30);a=p.parse_args();print(json.dumps(run(a.seed,a.n),indent=2))
