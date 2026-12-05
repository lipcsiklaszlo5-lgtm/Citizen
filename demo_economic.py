"""Synthetic, auditable integration with V0.17 contract and V0.13 meter records."""
import json
from nyirbator_security import demo
from contract_ops import ContractOps
from facility import FacilityOps
from economic import EconomicOps,plan

def run():
 k,u,sec,unified=demo(contract_review=True);c=ContractOps(u);e=EconomicOps(u);org='tourism';now=40320
 c.provision({'id':'synthetic-guarding','provider':'security_provider','client':org,'rate':3500,'mode':'sandbox','windows':[{'site':'synthetic-facility','start':0,'end':14400}]})
 c.claim('security_provider','c','synthetic-guarding',{'id':'synthetic-claim','site':'synthetic-facility','worker':'g1','start':0,'end':13800,'evidence':'synthetic only'},14400)
 c.confirm(org,'r','synthetic-guarding','synthetic-claim',14401)
 invoice=c.reconcile(org,'c','synthetic-guarding',{'ref':'synthetic-invoice','minutes':14400,'amount':840000},14402)
 f=FacilityOps(u,{(org,'synthetic-meter'):('synthetic-facility','kWh',100,200000,100)}, {})
 for i,v in enumerate([0,1050,2150,3350,4850]):f.record(org,'c','synthetic-meter',i,v,'synthetic reading',i*10080)
 snapshot=e.contract_snapshot(org,'c',['synthetic-guarding'],now);meter=e.meter_snapshot(f,org,'c','synthetic-meter',4,now)
 reserve=snapshot[0]['reserve_huf'];m={'mode':'sandbox','budgets':[1350000,1350000],'capacity':[24,24],'protected':{'normal':[reserve,850000],'stress':[reserve,850000]},'flexible':{'normal':{'energy':[meter['normal_week_huf'],400000],'maintenance':[150000,150000]},'stress':{'energy':[meter['stress_week_huf'],480000],'maintenance':[150000,170000]}},'receivables':1600000,'options':[]}
 def opt(id,bucket,cost,hours,normal,stress,unchanged=True):return {'id':id,'bucket':bucket,'cost':[cost,0],'hours':[hours,0],'savings':{'normal':[0,normal],'stress':[0,stress]},'group':'','approved_candidate':True,'service_unchanged':unchanged}
 m['options']=[opt('energy-efficiency','energy',80000,8,180000,140000),opt('preventive-maintenance','maintenance',60000,12,100000,85000),opt('unsafe-service-reduction','maintenance',10000,1,140000,140000,False)]
 p=plan(m);iid=e.review(org,'c',m,p,['synthetic-guarding'],snapshot,now,facility=f,meters=[{'snapshot':meter,'week':4,'bucket':'energy'}]);closed=0
 while True:
  offers=u.offer('c',now)
  if not offers:break
  for tid,_ in offers:
   j=u._job(tid);u.accept(j['org'],'c',tid,now);u.close(j['org'],'r',tid,'synthetic review complete, not expenditure approval',now+1);closed+=1
  now+=1
 receipts=unified.reconcile(org,'r',now)
 return {'synthetic':True,'invoice':invoice,'contract_snapshot':snapshot,'meter':meter,'model':m,'plan':p,'review_incident':iid,'closed_review_tasks':closed,'receipts':receipts,'audit_events':k.anchor()[0],'chain_valid':k.verify(),'live_actions':0}
if __name__=='__main__':print(json.dumps(run(),indent=2))
