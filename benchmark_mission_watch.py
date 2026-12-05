"""Replay V0.29 mixed fixtures via event-triggered missions, no browser requests."""
import csv,json,time
from pathlib import Path
from citizen import Rejected
from work import Work
from mission import COMMAND
from responsibility import Responsibility
from nyirbator_security import demo
from contract_ops import ContractOps
from benchmark_mixed_city import O,P,PRE,KINDS

def run():
 start=time.perf_counter();cases=[];sample=None
 for root in sorted(Path('fixtures_mixed').iterdir()):
  for kind in KINDS:
   folder=root/kind;k,u,sec,_=demo(contract_review=True);w=Work(u)
   ContractOps(u).provision({'id':'synthetic-guarding','provider':'security_provider','client':O,'rate':3500,'mode':'sandbox','windows':[{'site':'demo-facility','start':0,'end':60}]})
   sec.note('dispatch','c','demo-public','waste-demo','waste','synthetic',1);sec.route('dispatch','c','demo-public','waste-demo',1)
   sec.note('security_provider','g1','demo-facility','maintenance-demo','maintenance','synthetic',1);sec.route('security_provider','c','demo-facility','maintenance-demo',1)
   # Explicit scenario from the known fixture-generation contract (not model inference).
   previous={r['Mutató']:int(r['Érték']) for r in csv.DictReader((folder/'prior.csv').read_text(encoding='utf-8-sig').splitlines(),delimiter=';')}
   cost=previous['operating_cost']+500;budget=2*cost if kind!='no_budget' else cost-1000
   assumptions={'stress_pct':10,'future_budgets':[budget,budget],'capacity':[10,10],'basis':'synthetic scenario','options':[{'id':'energy-efficiency','bucket':'energy','cost':[100,0],'hours':[1,0],'savings':{'normal':[0,500],'stress':[0,300]},'group':'','approved_candidate':True,'service_unchanged':True}]}
   files=[{'name':p.name,'period':PRE if p.suffix=='.csv' else P,'raw':p.read_bytes()} for p in sorted(folder.iterdir())]
   wid=w.events.create_mission(O,'c',COMMAND.format(period=P),2,assumptions=assumptions)
   assert not w.events.tick(2)
   for f in files:w.s.a.data.ingest_document(O,'c',f['period'],f['raw'],Path(f['name']).suffix,2)
   queued=w.events.tick(2);assert len(queued)==1 and queued[0][1]['status']=='queued';t=queued[0][0];assert not w.events.tick(2)
   origin=w.inspect(O,'c',t)['event_origin'];assert origin['watch']==wid
   worker=Responsibility(w)
   for _ in range(2):assert worker.tick(2)==[{'task':t,'status':'running'}]
   # Reconstruct the runner from persisted checkpoints, not from its Python state.
   w=Work(u)
   worker=Responsibility(w)
   for _ in range(2):assert worker.tick(3)==[{'task':t,'status':'running'}]
   if kind=='stale':
    energy=cost-previous['maintenance_cost']-7000
    w.s.a.data.ingest_csv(O,'c',P,f'org;period;metric;unit;value\n{O};{P};energy_cost;HUF;{energy+1}\n'.encode(),4)
   assert worker.tick(4)[0]['task']==t;r=w._result(O,t);assert r is not None and not worker.tick(4)
   expected='awaiting_review' if kind in {'clean','duplicate'} else 'blocked';assert r['status']==expected,(root,kind,r['status'],r['data'].get('reason'))
   iid=None
   if r['status']=='awaiting_review':iid=w.approve(O,'r',t,5);assert w.approve(O,'r',t,5)==iid
   if sample is None and kind=='clean':sample=w.inspect(O,'c',t)
   closed=[];now=6
   while True:
    offers=u.offer('c',now)
    if not offers:break
    for tid,_ in offers:
     j=u._job(tid);u.accept(j['org'],'c',tid,now);u.close(j['org'],'r',tid,'synthetic review only',now+1);closed.append(j['category'])
    now+=1
   if kind=='stale':
    queued=w.events.tick(now);assert len(queued)==1;follow=queued[0][0]
    for _ in range(5):worker.tick(now)
    assert w._result(O,follow)['status']=='blocked'
   else:follow=None
   assert not w.events.tick(now)
   valid=k.verify();assert valid
   cases.append({'seed':root.name,'kind':kind,'status':r['status'],'reason':r['data'].get('reason'),'checkpoints':len(w.missions.checkpoints(O,t)),'source_count':len(files),'trigger_events':len(origin['events']),'followup':follow,'closed':closed,'audit_events':k.anchor()[0],'chain_valid':valid,'review_incident':iid});k.db.close()
 return {'synthetic':True,'reused_fixtures':True,'browser_resume_calls':0,'runner':'event watch + local responsibility worker','event_triggered_missions':sum(1+bool(x['followup']) for x in cases),'trigger_events':sum(x['trigger_events'] for x in cases),'followups':sum(bool(x['followup']) for x in cases),'cases':cases,'total':len(cases),'files':sum(x['source_count'] for x in cases),'checkpoints':sum(x['checkpoints'] for x in cases),'approved_reviews':sum(x['review_incident'] is not None for x in cases),'blocked':sum(x['status']=='blocked' for x in cases),'closed':sum(len(x['closed']) for x in cases),'audit_events':sum(x['audit_events'] for x in cases),'chain_valid':all(x['chain_valid'] for x in cases),'real_model_calls':0,'elapsed_s':round(time.perf_counter()-start,3)},sample
if __name__=='__main__':
 r,s=run();Path('benchmark_mission_watch_output.json').write_text(json.dumps(r,ensure_ascii=False,indent=2));Path('demo_mission_watch_output.json').write_text(json.dumps(s,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in r.items() if k!='cases'},indent=2))
