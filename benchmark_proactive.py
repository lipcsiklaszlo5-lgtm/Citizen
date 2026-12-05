"""Synthetic event-driven integration: actual imports, contracts and security routing."""
import json,time
from nyirbator_security import demo
from contract_ops import ContractOps
from work import Work,EXAMPLES

def run(n=30):
 k,u,s,_=demo(contract_review=True);w=Work(u);c=ContractOps(u)
 c.provision({'id':'synthetic-guarding','provider':'security_provider','client':'tourism','rate':3500,'mode':'sandbox','windows':[{'site':'demo-facility','start':0,'end':n*10+10}]})
 watches=[('tourism',EXAMPLES[0]),('tourism',EXAMPLES[3]),('maintenance',EXAMPLES[2]),('public_safety',EXAMPLES[2])]
 for org,text in watches:w.events.create(org,'c',text,1)
 assert not w.events.tick(1)
 reports=[];start=time.perf_counter();quiet=0
 for i in range(n):
  now=10+i*10
  for j,metric in enumerate(['energy_cost','operating_cost','receivables']):
   raw=f'org;period;metric;unit;value\ntourism;2026-11;{metric};HUF;{1000+i*10+j}\n'.encode();w.s.a.data.ingest_csv('tourism','c','2026-11',raw,now)
  s.note('security_provider','g1','demo-facility',f'm{i}','maintenance','synthetic',now);s.route('security_provider','c','demo-facility',f'm{i}',now)
  s.note('dispatch','c','demo-public',f'w{i}','waste','synthetic',now);s.route('dispatch','c','demo-public',f'w{i}',now)
  c.claim('security_provider','c','synthetic-guarding',{'id':f'claim{i}','site':'demo-facility','worker':'g1','start':now-9,'end':now-1,'evidence':'synthetic'},now);c.confirm('tourism','r','synthetic-guarding',f'claim{i}',now)
  result=w.events.tick(now);assert len(result)==4 and all(r['status']=='complete' for _,r in result);reports.extend(t for t,_ in result)
  assert not w.events.tick(now+1);quiet+=1
 batches=[json.loads(r[0]) for r in w.db.execute('SELECT body FROM work_event_batches')]
 out={'synthetic':True,'rounds':n,'watches':len(watches),'reports':len(reports),'unique_reports':len(set(reports)),'matched_event_references':sum(len(b['events']) for b in batches),'source_imports':3*n,'security_maintenance_events':n,'municipal_waste_events':n,'contract_confirmations':n,'quiet_ticks_without_duplicate':quiet,'audit_events':k.anchor()[0],'chain_valid':k.verify(),'new_jobs_from_watches':0,'upstream_routed_jobs':w.db.execute('SELECT count(*) FROM urban_jobs').fetchone()[0],'elapsed_s':round(time.perf_counter()-start,3),'real_model_calls':0}
 assert len(reports)==len(set(reports))==4*n and out['chain_valid'] and out['upstream_routed_jobs']==3*n
 # Sample actual work task plus trigger provenance, no raw security note exposed.
 sample=w.inspect('maintenance','c',next(iter(w.history('maintenance','c')))['id']);k.db.close();return out,sample
if __name__=='__main__':
 out,sample=run();print(json.dumps(out,indent=2));open('benchmark_proactive_output.json','w').write(json.dumps(out,indent=2));open('demo_proactive_output.json','w').write(json.dumps(sample,ensure_ascii=False,indent=2))
