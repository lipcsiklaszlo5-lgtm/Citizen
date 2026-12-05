"""Synthetic weekly readings, independent event labels, causal evaluation."""
import json, random, sys, time
from citizen import Kernel
from urban import UrbanOps
from facility import FacilityOps,KINDS

def run(seed=57293,n=36):
 rng=random.Random(seed);start=time.perf_counter(); k=Kernel();spec=json.load(open('nyirbator.json'))
 for org in ('dispatch','tourism','maintenance','culture'):
  k.install(org,spec)
  for actor,role in [('c','coordinator'),('r','reviewer'),('d','director')]:k.actor(org,actor,role)
 orgs=('tourism','maintenance','culture'); meters={}; obligations={}; params=[]
 for i in range(n):
  org=orgs[i%3];mid=f'm{i}';site=f'site{i}';base=rng.randint(80,450);unit='kWh' if i%2 else 'm3';price=rng.randint(10,50);floor=max(8,round(.1*base));meters[org,mid]=(site,unit,price,round(1.7*base*price),floor);obligations[org,f'o{i}']=(site,15,2);params.append((org,mid,base,floor))
 routes={(org,kind):('maintenance','tech',3,10080) for org in orgs for kind in KINDS};resources={f'team{i}':('maintenance',{'tech'},{'maintenance'}) for i in range(3)}
 u=UrbanOps(k,routes,resources,duration_estimates={x:15 for x in KINDS});f=FacilityOps(u,meters,obligations)
 scores={s:{key:0 for key in ('tp','fp','fn','tn')} for s in ('citizen','previous_week')}; counts={key:0 for key in ('readings','gaps','resets','budget','obligations','jobs_closed','evaluated')};data={}
 for org,mid,base,floor in params:
  value=rng.randint(10000,30000); f.record(org,'c',mid,0,value,'initial',0);counts['readings']+=1;data[org,mid]=[value,None]
 for w in range(1,27):
  now=w*10080
  for org,mid,base,floor in params:
   v,last=data[org,mid]; anomaly=w>=9 and rng.random()<.10; actual=max(1,round(base+rng.gauss(0,base*.07)+(base*rng.uniform(.45,.9) if anomaly else 0)))
   v+=actual; f.record(org,'c',mid,w,v,f'weekly-{w}',now);counts['readings']+=1
   if w>=9:
    r=f.assess(org,'c',mid,w,now); kinds={k.db.execute('SELECT kind FROM facility_alerts WHERE org=? AND id=?',(org,a)).fetchone()[0] for a in r['alerts']}
    counts['budget']+=int('budget_review' in kinds);counts['evaluated']+=1
    assert r['consumption']==actual
    for name,pred in [('citizen','consumption_review' in kinds),('previous_week',actual-last>max(floor,.25*last))]:scores[name]['tp' if pred and anomaly else 'fp' if pred else 'fn' if anomaly else 'tn']+=1
   data[org,mid]=[v,actual]
  for org in orgs:f.scan_obligations(org,'c',w,now)
  t=now
  while True:
   offers=u.offer('c',t,strategy='optimized')
   if not offers:break
   for j,r in offers:u.accept('maintenance','c',j,t);u.close('maintenance','r',j,'synthetic inspection evidence',t+15);counts['jobs_closed']+=1
   t+=16
 # Missing readings and reset on different meters, with no synthetic consumption estimate.
 for i,(org,mid,base,floor) in enumerate(params):
  now=27*10080
  if i%2:f.record(org,'c',mid,27,0,'replacement',now);counts['readings']+=1
  r=f.assess(org,'c',mid,27,now);assert r['consumption'] is None
  kind=k.db.execute('SELECT kind FROM facility_alerts WHERE org=? AND id=?',(org,r['alerts'][0])).fetchone()[0];counts['gaps' if kind=='meter_gap_review' else 'resets']+=1
 t=27*10080
 while True:
  offers=u.offer('c',t,strategy='optimized')
  if not offers:break
  for j,r in offers:u.accept('maintenance','c',j,t);u.close('maintenance','r',j,'synthetic investigation',t+15);counts['jobs_closed']+=1
  t+=16
 counts['obligations']=k.db.execute("SELECT count(*) FROM facility_alerts WHERE kind='obligation_review'").fetchone()[0]
 counts['audit_events']=k.db.execute('SELECT count(*) FROM events').fetchone()[0]
 for s in scores.values():s['precision']=s['tp']/max(1,s['tp']+s['fp']);s['recall']=s['tp']/max(1,s['tp']+s['fn'])
 return {'seed':seed,'meters':n,'scores':scores,'counts':counts,'integrity':k.verify(),'seconds':round(time.perf_counter()-start,3)}
if __name__=='__main__':print(json.dumps(run(int(sys.argv[1]) if len(sys.argv)>1 else 57293),indent=2))
