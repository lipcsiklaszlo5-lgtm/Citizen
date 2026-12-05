"""Paired synthetic incident streams, actual UrbanOps lifecycle, no real city data."""
import random, json,time,collections,sys
from citizen import Kernel
from urban import UrbanOps
ROUTES={('tourism','pump_inspect'):('maintenance','tech',5,45),('tourism','reopen_review'):('tourism','tech',4,100),('dispatch','street_fault'):('maintenance','tech',4,60),('maintenance','routine'):('maintenance','tech',1,180),('dispatch','public_space'):('publicspace','field',3,90),('finance','expense_review'):('finance','review',2,120)}
RES={'van1':('maintenance',{'tech'},{'maintenance','tourism'}),'van2':('maintenance',{'tech'},{'maintenance','tourism'}),'field':('publicspace',{'field'},{'publicspace'}),'desk':('finance',{'review'},{'finance'})}
ORGS=('dispatch','tourism','maintenance','publicspace','finance')
def stream(seed,load):
 r=random.Random(seed); out=[]
 for i in range(90):
  src,cats=r.choices([('tourism',['pump_inspect','reopen_review']),('dispatch',['street_fault']),('maintenance',['routine']),('dispatch',['public_space']),('finance',['expense_review'])],weights=[15,15,40,20,10])[0]
  out.append((r.randrange(load),str(i),src,cats,[r.randrange(7,22) for _ in cats]))
 return sorted(out)
def simulate(events,strategy):
 k=Kernel();spec=json.load(open('nyirbator.json'))
 for org in ORGS:
  k.install(org,spec)
  for a,role in [('c','coordinator'),('r','reviewer'),('d','director')]:k.actor(org,a,role)
 o=UrbanOps(k,ROUTES,RES,duration_estimates={v:14 for _,v in ROUTES}); duration={}; pending=list(events); active={}; stats=collections.Counter(); wait=collections.defaultdict(list); now=0
 while pending or active or k.db.execute("SELECT 1 FROM urban_jobs WHERE state='queued'").fetchone():
  for t,(end,org) in list(active.items()):
   if end<=now:
    o.close(org,'r',t,'synthetic completion',now);del active[t];j=o._job(t);stats['completed']+=1;stats['late']+=now>j['due'];stats['urgent_late']+=j['priority']>=4 and now>j['due'];stats['routine_late']+=j['priority']==1 and now>j['due']
  while pending and pending[0][0]<=now:
   at,e,src,cats,ds=pending.pop(0);iid=o.report(src,'c',e,cats,'synthetic site',at)
   from citizen import digest
   for idx,d in enumerate(ds):duration[digest([iid,idx])]=d
  for t,r in o.offer('c',now,strategy=strategy):
   j=o._job(t);o.accept(j['org'],'c',t,now);active[t]=(now+duration[t],j['org']);wait['urgent' if j['priority']>=4 else 'other'].append(now-j['created']);stats['urgent']+=j['priority']>=4
  assert len(active)==len({o._job(t)['resource'] for t in active})
  # Event-driven clock; completions and reports are the only dispatch opportunities.
  future=[x[0] for x in active.values()]+([pending[0][0]] if pending else [])
  if not future:break
  now=min(future)
 assert stats['completed']==sum(len(e[3]) for e in events) and k.verify();stats['audit_events']=k.anchor()[0];stats['makespan']=now
 stats['max_other_wait']=max(wait['other'],default=0);stats['urgent_wait_sum']=sum(wait['urgent']);stats['other_wait_sum']=sum(wait['other']);stats['other']=len(wait['other']);return dict(stats)
def run(seed_base=19300):
 start=time.perf_counter();out={}
 for name,load in [('normal',720),('peak',360),('overload',180)]:
  rows=[]
  for seed in range(10):
   es=stream(seed_base+seed,load);rows.append({s:simulate(es,s) for s in ('fifo','priority','optimized')})
  totals={s:dict(collections.Counter({key:sum(row[s][key] for row in rows) for key in rows[0][s]})) for s in ('fifo','priority','optimized')}
  out[name]={'totals':totals,'trials':rows}
 return {'scenarios':out,'seconds':round(time.perf_counter()-start,3),'llm_calls':0}
if __name__=='__main__':print(json.dumps(run(int(sys.argv[1]) if len(sys.argv)>1 else 19300),indent=2))
