"""Paired workload, same source inputs/durations/resources. No real municipal data."""
import collections, json, random, time, sys
from pathlib import Path
from dataclasses import replace
from citizen import Kernel,digest
from urban import UrbanOps
from dispatch import Dispatch
from facility import FacilityOps,KINDS
from prediction import PredictionOps,fit
from benchmark_prediction import make as make_series
from cityops import CityOps
from discovery import run as discover
from unified import UnifiedCity
from test_dispatch import RULES,APPROVED,ROUTES as DISPATCH_ROUTES
BASE=9*10080
ORGS=('dispatch','tourism','maintenance','publicspace','finance','varos','kultura','turizmus')
ROUTES={**DISPATCH_ROUTES,('tourism','pump_inspect'):('tourism','tech',4,60),('tourism','reopen_review'):('tourism','tech',3,100),('maintenance','routine'):('maintenance','tech',1,180)}
for kind in KINDS:ROUTES['tourism',kind]=('tourism','tech',3 if kind!='budget_review' else 2,120)
for kind in ('weekly_capacity_or_budget','daily_capacity','forecast_review','measurement_anomaly'):ROUTES['maintenance','prediction_'+kind]=('maintenance','tech',3,120)
for org in ('varos','kultura','turizmus'):
 for reason in ('ambiguous','conflict','missing','identity_confirmation'):ROUTES[org,'evidence_'+reason]=('finance','review',2,180)
EST={cat:12 for _,cat in ROUTES}

def make(pooled=True,path=':memory:'):
 k=Kernel(path);spec=json.loads(Path(__file__).with_name('nyirbator.json').read_text())
 for org in ORGS:
  k.install(org,spec)
  for a,r in [('c','coordinator'),('r','reviewer'),('d','director')]:k.actor(org,a,r)
 k.actor('dispatch','dispatch_service','coordinator')
 pool={'tourism','maintenance'};res={'tech_m':('maintenance',{'tech'},pool if pooled else {'maintenance'}),'tech_t':('tourism',{'tech'},pool if pooled else {'tourism'}),'field':('publicspace',{'inspect'},{'publicspace'}),'finance':('finance',{'review'},{'finance'})}
 u=UrbanOps(k,ROUTES,res,duration_estimates=EST)
 sites={'park':{f'a{i}' for i in range(100)}}
 d=Dispatch(u,sources={'dispatch','tourism'},sites=sites,rules=RULES,approved_texts=APPROVED)
 meters={('tourism',f'm{i}'):(f'facility{i}','m3',100,16000,15) for i in range(4)};ob={('tourism','inspection'):('facility0',9,1)}
 f=FacilityOps(u,meters,ob);c=CityOps(k);x=UnifiedCity(u)
 return k,u,d,f,c,x

def workload(seed,span):
 r=random.Random(seed); out=[]
 for i in range(44):
  kind=r.choices(['light','water','waste','routine','pump'],[25,15,12,30,18])[0]
  out.append((BASE+r.randrange(span),i,kind))
 return sorted(out)

def simulate(seed,span,cases,mode):
 k,u,d,f,c,x=make(mode!='silo_priority');rng=random.Random(seed+100000);counts=collections.Counter();stats=collections.Counter();active={};pending=workload(seed,span);dur_seed=seed
 # Eight historical measurements, then current week with one gap and one reset.
 for i in range(4):
  v=10000
  for w in range(9):
   if w:v+=rng.randrange(95,106)
   f.record('tourism','c',f'm{i}',w,v,f'historical-{w}',w*10080)
  if i!=2:f.record('tourism','c',f'm{i}',9,0 if i==3 else v+(220 if i==0 else 100),'current-week',BASE)
  a=f.assess('tourism','c',f'm{i}',9,BASE);counts['facility_alerts']+=len(a['alerts'])
 counts['facility_alerts']+=len(f.scan_obligations('tourism','c',9,BASE))
 # Causal prediction from historical values only, thresholds are scenario assumptions.
 s=replace(make_series(seed,'maintenance'),org='maintenance');p=PredictionOps(k,{(s.org,s.site,s.metric):{'unit':s.unit,'owner':'r','weekly_limit':120}})
 for tid in p.publish(s.org,'c',s,fit(s),210,BASE):u.from_prediction(s.org,'c',tid,BASE);counts['prediction_alerts']+=1
 # Real parsed mixed-format files, all evidence requires review.
 for org in ('varos','kultura','turizmus'):
  for t in c.ingest(org,'c',[z for z in cases if z['records'][0]['org']==org][:3],BASE):u.from_evidence(org,'c',t,BASE);counts['evidence_reviews']+=1
 now=BASE;max_wait=0
 texts={'light':'A lámpa hibás.','water':'Csőtörés történt.','waste':'Illegális hulladék van itt.'}
 while True:
  for tid,(end,org) in list(active.items()):
   if end<=now:
    u.close(org,'r',tid,'synthetic independent completion '+tid,now);del active[tid];j=u._job(tid);stats['completed']+=1;stats['late']+=now>j['due'];stats['urgent_late']+=j['priority']>=4 and now>j['due'];stats['urgent']+=j['priority']>=4;stats['tardiness']+=max(0,now-j['due'])
  while pending and pending[0][0]<=now:
   at,i,kind=pending.pop(0)
   if kind in texts:
    a=d.ingest('dispatch','c',str(i),texts[kind],'park',f'a{i}',at,episode=f'episode-{i}');assert a['state']=='routed';counts['dispatch_new']+=1
    b=d.ingest('tourism','c',str(i),texts[kind],'park',f'a{i}',at,episode=f'episode-{i}');assert b['state']=='linked';counts['dispatch_links']+=1
   elif kind=='pump':u.report('tourism','c',str(i),['pump_inspect','reopen_review'],'pool',at);counts['manual']+=1
   else:u.report('maintenance','c',str(i),['routine'],'depot',at);counts['manual']+=1
  for tid,res in u.offer('c',now,strategy='optimized' if mode=='pool_optimized' else 'priority'):
   j=u._job(tid);u.accept(j['org'],'c',tid,now);duration=8+int(digest([dur_seed,tid])[:8],16)%13;active[tid]=(now+duration,j['org']);max_wait=max(max_wait,now-j['created']);stats['shared_assignments']+=u.resources[res][0]!=j['org']
  assert len(active)==len({u._job(t)['resource'] for t in active})
  future=[a[0] for a in active.values()]+([pending[0][0]] if pending else [])
  if not future:break
  now=min(future)
 assert not k.db.execute("SELECT 1 FROM urban_jobs WHERE state!='closed'").fetchone()
 for org in ORGS:x.reconcile(org,'r',now)
 for org in ORGS:assert not x.reconcile(org,'r',now)
 n=k.db.execute('SELECT count(*) FROM urban_incidents').fetchone()[0];assert sum(len(x.receipts(org,'r')) for org in ORGS)==n
 assert k.verify();stats['receipts']=n;stats['max_wait']=max_wait;stats['makespan']=now-BASE;stats['audit_events']=k.anchor()[0];stats['integrity']=1
 origins=collections.Counter(json.loads(r[0])['origin'] for r in k.db.execute('SELECT body FROM urban_incidents'))
 assert set(origins)=={'facility','prediction','evidence','dispatch','manual'}
 k.db.close();return {'stats':dict(stats),'sources':dict(counts),'origins':dict(origins)}

def run(seed=58130,n=5):
 start=time.perf_counter(); cases=discover(Path(__file__).parent/'fixtures_v07'/'1731'/'input')['cases'];out={}
 for label,span in [('normal',600),('peak',320),('overload',160)]:
  rows=[]
  for i in range(n):
   row={mode:simulate(seed+i,span,cases,mode) for mode in ('silo_priority','pool_priority','pool_optimized')}
   assert len({r['stats']['completed'] for r in row.values()})==1;rows.append(row)
  out[label]={'trials':rows,'totals':{mode:dict(sum((collections.Counter(row[mode]['stats']) for row in rows),collections.Counter())) for mode in rows[0]}}
 return {'seed':seed,'trials_per_load':n,'scenarios':out,'seconds':round(time.perf_counter()-start,3),'llm_calls':0,'document_fixture':'V0.7/1731 (reused)'}
if __name__=='__main__':print(json.dumps(run(int(sys.argv[1]) if len(sys.argv)>1 else 58130),indent=2))
