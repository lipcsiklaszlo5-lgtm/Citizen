"""Forward synthetic comparison; all three policies see identical history, not future."""
import json, random, time
from collections import defaultdict
from test_continuous import setup,train,base,prep,assumptions,O,CTX,finish_learned
from benchmark_continuous import REGIMES

EXTRA={
 'near_break_even':((125,155),(115,124),(115,155),(115,135)),
 'variable_but_profitable':((130,250),(100,125),(130,250),(100,125)),
 'gradually_improving':((140,180),(110,120),(210,250),(100,115)),
 'gradually_deteriorating':((170,250),(105,120),(100,155),(115,145)),
}

def run(seed=2219,n=40):
 rng=random.Random(seed);started=time.perf_counter();out={}
 for name,(hist,hcost,future,fcost) in (REGIMES|EXTRA).items():
  counts=defaultdict(int)
  for i in range(n):
   k,u,s,c=setup();gs=[rng.randint(*hist) for _ in range(3)];cost=rng.randint(*hcost)
   if name=='gradually_improving':gs.sort()
   if name=='gradually_deteriorating':gs.sort(reverse=True)
   train(k,u,s,c,gs,cost=cost);base(s,'2026-01',100)
   _,d0=s.propose(O,'c','2026-01',assumptions(),101)
   _,d1=s.propose(O,'c','2026-01',prep(c),101)
   rid,d2=s.propose(O,'c','2026-01',c.prepare(O,'c','2026-01',assumptions(),{'efficiency':CTX},100,method='adaptive_v2'),101)
   observed=rng.randint(*future);actual_cost=rng.randint(*fcost);actual_net=observed-actual_cost
   for tag,d in [('base',d0),('worst',d1),('adaptive',d2)]:
    op=d['model']['options'][0];pred=op['savings']['normal'][1]-sum(op['cost']);chosen=bool(d['plan']['result']['selected'])
    counts[tag+'_abs_net_error']+=abs(pred-actual_net);counts[tag+'_chosen']+=chosen
    counts[tag+'_lossful_choice']+=chosen and actual_net<0
    counts[tag+'_missed_profitable']+=(not chosen) and actual_net>0
    counts[tag+'_realized_net_if_followed']+=actual_net if chosen else 0
   if d2['plan']['result']['selected'] and actual_net<=0:
    finish_learned(k,u,s,c,rid,102,observed,actual_cost)
    counts['repeat_after_nonpositive_tested']+=1
    p=c.prepare(O,'c','2026-05',assumptions(),{'efficiency':CTX},110,method='adaptive_v2')
    counts['repeat_after_nonpositive_blocked']+=not p['options'][0]['approved_candidate']
   counts['audit_pass']+=k.verify();k.db.close()
  out[name]=dict(counts)
 return {'synthetic':True,'seed':seed,'scenarios_per_regime':n,'historical_trials_per_scenario':3,'regimes':out,'seconds':round(time.perf_counter()-started,3),'llm_calls':0}
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--seed',type=int,default=2219);p.add_argument('--n',type=int,default=40);a=p.parse_args();print(json.dumps(run(a.seed,a.n),indent=2))
