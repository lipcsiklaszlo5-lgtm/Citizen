"""Synthetic municipal end-to-end illustration with security and dispatch retained."""
import json
from strategic import StrategicOps
from contract_ops import ContractOps
from nyirbator_security import demo

def run():
 k,u,sec,x=demo(contract_review=True);s=StrategicOps(u);c=ContractOps(u);org='tourism'
 c.provision({'id':'synthetic-guarding','provider':'security_provider','client':org,'rate':3500,'mode':'sandbox','windows':[{'site':'demo-facility','start':0,'end':14400}]})
 c.claim('security_provider','c','synthetic-guarding',{'id':'synthetic-claim','site':'demo-facility','worker':'g1','start':0,'end':13800,'evidence':'synthetic only'},14400)
 c.confirm(org,'r','synthetic-guarding','synthetic-claim',14401)
 c.reconcile(org,'c','synthetic-guarding',{'ref':'synthetic-invoice','minutes':14400,'amount':840000},14402)
 sec.note('dispatch','c','demo-public','waste-demo','waste','synthetic',14403);sec.route('dispatch','c','demo-public','waste-demo',14403)
 sec.note('security_provider','g1','demo-facility','maintenance-demo','maintenance','synthetic',14403);sec.route('security_provider','c','demo-facility','maintenance-demo',14403)
 def load(period,values):
  raw=('org;period;metric;unit;value\n'+'\n'.join(f'{org};{period};{m};HUF;{v}' for m,v in values.items())).encode();s.a.data.ingest_csv(org,'c',period,raw,14404)
 load('2026-10',{'operating_cost':1140000,'energy_cost':100000,'maintenance_cost':140000})
 load('2026-11',{'operating_cost':1200000,'energy_cost':140000,'maintenance_cost':160000,'operating_budget':1500000,'receivables':1600000})
 def option(id,bucket,cost,hours,normal,stress,unchanged=True):return {'id':id,'bucket':bucket,'cost':[cost,0],'hours':[hours,0],'savings':{'normal':[0,normal],'stress':[0,stress]},'group':'','approved_candidate':True,'service_unchanged':unchanged}
 a={'stress_pct':10,'future_budgets':[1500000,1500000],'capacity':[24,24],'basis':'synthetic assumptions: current monthly costs repeat; stress uplift 10%; intervention effects are estimates','options':[option('energy-efficiency','energy',30000,6,80000,60000),option('preventive-maintenance','maintenance',40000,10,110000,85000),option('protected-service-cut','maintenance',1000,1,100000,100000,False)]}
 now=15000;rid,d=s.propose(org,'c','2026-11',a,now);iid=s.approve_review(org,'r',rid,now+1);now+=1
 closed=[]
 while True:
  offers=u.offer('c',now)
  if not offers:break
  for tid,_ in offers:
   j=u._job(tid);u.accept(j['org'],'c',tid,now);u.close(j['org'],'r',tid,'synthetic review complete, not spending approval',now+1);closed.append(j['category'])
  now+=1
 receipts=sum(len(x.reconcile(o,'r',now)) for o in (org,'dispatch','security_provider'))
 return {'synthetic':True,'proposal':rid,'review_incident':iid,'findings':d['findings'],'contract_reserve':sum(x['reserve_huf'] for x in d['inputs']['contracts']),'model':d['model'],'plan':d['plan'],'closed_task_categories':closed,'receipts':receipts,'audit_events':k.anchor()[0],'chain_valid':k.verify(),'live_actions':0}
if __name__=='__main__':print(json.dumps(run(),indent=2,ensure_ascii=False))
