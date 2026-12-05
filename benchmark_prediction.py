import json, random, math, time, collections
from datetime import date
import numpy as np
from prediction import *
from citizen import Kernel

# Distinct seeds and held-out chronological period; no real city data.
def make(seed,domain,scenario='stable'):
 r=random.Random(seed); out=[]
 for t in range(217):
  season=math.sin(2*math.pi*t/7)
  if domain=='energy':v=230+1.1*t+38*season+r.gauss(0,12)
  elif domain=='maintenance':v=13+.065*t+4*season+r.gauss(0,2.4)
  else:v=125000+510*t+19000*season+r.gauss(0,8500)
  if scenario=='drift' and t>=161:v*=1.6
  if scenario=='noise':v={'energy':300,'maintenance':18,'expense':180000}[domain]+r.gauss(0,{'energy':55,'maintenance':6,'expense':42000}[domain])
  out.append(round(max(0,v),2))
 return Series('tourism' if domain=='energy' else 'operations','site-'+str(seed),domain,{'energy':'kWh','maintenance':'hours','expense':'HUF'}[domain],date(2026,1,1),tuple(out))

def run():
 start=time.perf_counter(); result={}; samples=[]
 for scenario in ('stable','drift','noise'):
  result[scenario]={}
  for domain in ('energy','maintenance','expense'):
   rows=[]; models=collections.Counter(); anomaly=[]; gates=collections.Counter(); accepted=[]; first_detection=[]
   for seed in range(100,112):
    s=make(seed,domain,scenario); f=fit(s); models[f.model]+=1
    if scenario=='drift':
     hits=[o-161 for o in range(162,185) if reliability(s,f,o)['state']=='suspended']; first_detection.append(min(hits) if hits else None)
    for o in range(161,211,7):
     a=observed(s,o); p=forecast(s,f,o); e=np.abs(a-p['point']); b=np.abs(a-predict(s,o,'weekly')); m=np.abs(a-predict(s,o,'last'))
     row=[e.sum(),b.sum(),m.sum(),int(((a>=p['low'])&(a<=p['high'])).sum()),len(a)];rows.append(row)
     state=reliability(s,f,o)['state'];gates[state]+=1
     if state=='usable':accepted.append(row)
     if scenario=='stable' and domain=='energy' and seed==100:samples.append({'date':p['dates'][0],'actual':float(a[0]),'prediction':p['point'][0],'weekly':float(predict(s,o,'weekly')[0])})
    if scenario=='stable':
     # Independent injected anomaly on final day; compare clean and injected observations.
     base=advice(s,f,217)[1]; y=list(s.values);y[-1]+=max(f.widths[0]*5,y[-1]*.6); z=Series(s.org,s.site,s.metric,s.unit,s.start,tuple(y)); bad=advice(z,f,217)[1]
     anomaly.append([any(x['kind']=='measurement_anomaly' for x in base),any(x['kind']=='measurement_anomaly' for x in bad)])
   e,b,m,c,n=np.sum(rows,axis=0);result[scenario][domain]={'forecast_values':int(n),'mae':float(e/n),'weekly_mae':float(b/n),'last_mae':float(m/n),'improvement_weekly_pct':float(100*(1-e/b)),'band_coverage_pct':float(100*c/n),'models':dict(models),'anomaly_clean_flags':sum(x[0] for x in anomaly),'injected_anomalies_detected':sum(x[1] for x in anomaly),'anomaly_trials':len(anomaly),'gate_counts':dict(gates),'accepted_coverage_pct':float(100*np.sum(accepted,axis=0)[3]/np.sum(accepted,axis=0)[4]) if accepted else None,'drift_detection_days':first_detection}
 # Scoped operational task generation with independent data sets.
 k=Kernel();spec=json.load(open('nyirbator.json'));policies={}; ss=[]
 for org in ('tourism','operations'):
  k.install(org,spec);k.actor(org,'coord','coordinator');k.actor(org,'review','reviewer')
 for domain in ('energy','maintenance','expense'):
  s=make(200,domain); f=fit(s); p=forecast(s,f,210);policy={'unit':s.unit,'owner':'review','weekly_limit':{'energy':2200,'maintenance':140,'expense':1350000}[domain]};policies[(s.org,s.site,s.metric)]=policy;ss.append((s,f))
 ops=PredictionOps(k,policies);tasks=[]
 for s,f in ss:tasks.extend(ops.publish(s.org,'coord',s,f,210,210))
 return {'results':result,'sample':samples,'operations':{'tasks':len(tasks),'tourism_inbox':len(ops.inbox('tourism','review')),'operations_inbox':len(ops.inbox('operations','review'))},'seconds':time.perf_counter()-start}
if __name__=='__main__':
 res=run();open('benchmark_prediction.json','w').write(json.dumps(res,indent=2));print(json.dumps(res,indent=2))
