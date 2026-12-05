"""One shared Nyírbátor reference sandbox, not real institutional data."""
import json
from analyst import BusinessAnalyst
from citizen import digest
from nyirbator_security import demo
from contract_ops import ContractOps
from unified import UnifiedCity

def run():
 k,u,sec,x=demo(contract_review=True);a=BusinessAnalyst(u);c=ContractOps(u)
 c.provision({'id':'demo-guarding','provider':'security_provider','client':'tourism','rate':3500,'mode':'sandbox','windows':[{'site':'demo-facility','start':0,'end':14400}]})
 c.claim('security_provider','c','demo-guarding',{'id':'demo-claim','site':'demo-facility','worker':'g1','start':0,'end':13800,'evidence':'synthetic'},14400)
 c.confirm('tourism','r','demo-guarding','demo-claim',14401)
 c.reconcile('tourism','c','demo-guarding',{'ref':'demo-invoice','minutes':14400,'amount':840000},14402)
 sec.note('dispatch','c','demo-public','demo-waste','waste','synthetic',14403);sec.route('dispatch','c','demo-public','demo-waste',14403)
 def load(org,period,rows):
  b=('org;period;metric;unit;value\n'+'\n'.join(f'{org};{period};{m};{unit};{v}' for m,unit,v in rows)).encode();return a.data.ingest_csv(org,'c',period,b,14404)
 p='2026-11';old='2026-10'
 load('tourism',old,[('energy_cost','HUF',100000)])
 load('tourism',p,[('energy_cost','HUF',140000),('operating_cost','HUF',1200000),('operating_budget','HUF',1150000),('security_required','minute',14400),('security_verified','minute',13800)])
 load('public_safety',old,[('waste_cases','count',20)]);load('public_safety',p,[('waste_cases','count',29)])
 load('maintenance',old,[('maintenance_cost','HUF',110000)]);load('maintenance',p,[('maintenance_cost','HUF',140000)])
 now=15000;reports={o:a.report(o,'c',p,now) for o in ('tourism','maintenance','public_safety')}
 iid=a.queue_finance_review('tourism','c',digest(reports['tourism']),p,now)
 closed=0
 while True:
  offers=u.offer('c',now)
  if not offers:break
  for tid,_ in offers:
   j=u._job(tid);u.accept(j['org'],'c',tid,now);u.close(j['org'],'r',tid,'synthetic review complete',now+1);closed+=1
  now+=1
 return {'synthetic':True,'reports':{o:{'findings':r['findings'],'current_ops':r['current_ops'],'payment_authorized':False} for o,r in reports.items()},'finance_review':iid,'closed_tasks':closed,'audit_events':k.anchor()[0],'chain_valid':k.verify(),'live_actions':0}
if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False,indent=2))
