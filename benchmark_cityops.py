import json,time,collections
from pathlib import Path
from discovery import run
from citizen import Kernel
from cityops import CityOps

def benchmark(root):
 start=time.perf_counter(); totals=collections.Counter(); reasons=collections.Counter(); batches=[]
 for folder in sorted(Path(root).iterdir()):
  if not (folder/'input').is_dir():continue
  k=Kernel();s=json.loads(Path(__file__).with_name('nyirbator.json').read_text());o=CityOps(k,[('varos','kultura')]);result=run(folder/'input');count=0
  for org in ('varos','kultura','turizmus'):
   k.install(org,s)
   for actor,role in [('c','coordinator'),('r','reviewer'),('d','director')]:k.actor(org,actor,role)
   cases=[c for c in result['cases'] if c['records'][0]['org']==org];tasks=o.ingest(org,'c',cases,1);a=k.anchor();assert o.ingest(org,'c',cases,1)==tasks and k.anchor()==a
   for t in tasks:o.assign(org,'c',t,'r',2);reasons[o._task(org,t)['reason']]+=1
   g=o.graph(org,'d'); totals['nodes']+=len(g['nodes']);totals['edges']+=len(g['edges']);totals['assigned']+=len(tasks); count+=len(tasks)
   assert g['financial_authorizations']==0
  assert count==len(result['cases']) and k.verify();totals['files']+=len(list((folder/'input').iterdir()));totals['records']+=len(result['records']);totals['cases']+=count;totals['unlinked']+=len(result['unlinked']);totals['intake_issues']+=len(result['issues']);totals['audit_events']+=k.anchor()[0];batches.append({'seed':folder.name,'cases':count,'audit_valid':True,'overview':o.overview('d',['varos','kultura','turizmus'])})
 return {'totals':dict(totals),'reasons':dict(reasons),'batches':batches,'seconds':round(time.perf_counter()-start,3),'llm_calls':0}
if __name__=='__main__':print(json.dumps(benchmark('fixtures_v07'),indent=2))
