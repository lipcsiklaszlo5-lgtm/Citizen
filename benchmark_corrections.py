"""Replay original mixed-document fixtures; fix only selected synthetic errors."""
import json,sys
from pathlib import Path
from citizen import Rejected,digest
from corrections import CorrectionOps,source
from strategic import StrategicOps
from nyirbator_security import demo
from contract_ops import ContractOps
from analyst import UNITS
from benchmark_mixed_city import O,P,PRE,KINDS

FIX={'conflict':'budget.docx','missing':'security.pdf','wrong_unit':'budget.docx','foreign_scope':'budget.docx','broken_pdf':'security.pdf','formula':'current.xlsx','stale':'current.xlsx','wrong_period':'budget.docx','bad_value':'security.pdf'}
def run(root):
 results=[]
 for kind in KINDS:
  k,u,sec,x=demo(contract_review=True);s=StrategicOps(u);d=s.a.data;c=CorrectionOps(d)
  ContractOps(u).provision({'id':'synthetic-guarding','provider':'security_provider','client':O,'rate':3500,'mode':'sandbox','windows':[{'site':'demo-facility','start':0,'end':60}]})
  sec.note('dispatch','c','demo-public','waste-demo','waste','synthetic',1);sec.route('dispatch','c','demo-public','waste-demo',1)
  sec.note('security_provider','g1','demo-facility','maintenance-demo','maintenance','synthetic',1);sec.route('security_provider','c','demo-facility','maintenance-demo',1)
  folder=root/kind;ids={}
  for p in sorted(folder.iterdir()):ids[p.name]=d.ingest_document(O,'c',PRE if p.suffix=='.csv' else P,p.read_bytes(),p.suffix,2)
  before=d.snapshot(O,'c',P,3);prev=d.snapshot(O,'c',PRE,3)
  # Independent fixture generation invariants (see benchmark_mixed_city.py).
  cost=prev['facts']['operating_cost']['value']+500;maint=prev['facts']['maintenance_cost']['value'];energy=cost-maint-7000;budget=2*cost if kind!='no_budget' else cost-1000
  assumptions={'stress_pct':10,'future_budgets':[budget,budget],'capacity':[10,10],'basis':'synthetic scenario','options':[{'id':'energy-efficiency','bucket':'energy','cost':[100,0],'hours':[1,0],'savings':{'normal':[0,500],'stress':[0,300]},'group':'','approved_candidate':True,'service_unchanged':True}]}
  rid=None;initial='blocked'
  try:
   rid,plan=s.propose(O,'c',P,assumptions,3);initial=plan['plan']['status']
  except Rejected:pass
  restored=False;historical=True;pending_inert=True;archive_ok=True;stale_blocked=None
  if kind in FIX:
   target=FIX[kind];old=ids[target]
   if target=='budget.docx':values={'maintenance_cost':maint,'operating_budget':budget,**({'energy_cost':energy} if kind=='conflict' else {})}
   elif target=='security.pdf':values={'receivables':100000,'security_required':60,'security_verified':50}
   else:values={'energy_cost':energy+(1 if kind=='stale' else 0),'operating_cost':cost}
   raw=('org;period;metric;unit;value\n'+'\n'.join(f'{O};{P};{m};{UNITS[m]};{v}' for m,v in values.items())).encode()
   pid=c.propose(O,'c',P,old,raw,'.csv','synthetic replacement based on fixture generation invariants',4)
   pending_inert=d.snapshot(O,'c',P,4)==before
   new=c.approve(O,'r',pid,5)
   historical=d.snapshot(O,'c',P,4)==before
   archive_ok=source(d,O,'r',old)['raw']==(folder/target).read_bytes() and source(d,O,'r',new)['raw']==raw
   after=d.snapshot(O,'c',P,5);restored=not after['issues'] and not after['conflicts'] and len(after['facts'])==7
   if rid is not None and initial=='review_candidate':
    try:s.approve_review(O,'r',rid,6);stale_blocked=False
    except Rejected:stale_blocked=True
  final='blocked'
  try:
   rid2,pl=s.propose(O,'c',P,assumptions,6)
   s.approve_review(O,'r',rid2,7);final='review_queued'
  except Rejected:pass
  closed=[];now=8
  while True:
   offers=u.offer('c',now)
   if not offers:break
   for tid,_ in offers:
    j=u._job(tid);u.accept(j['org'],'c',tid,now);u.close(j['org'],'r',tid,'synthetic review only',now+1);closed.append(j['category'])
   now+=1
  expected='blocked' if kind=='no_budget' else 'review_queued';valid=k.verify()
  ok=final==expected and valid and historical and pending_inert and archive_ok and (kind not in FIX or restored) and (kind!='stale' or stale_blocked is True)
  results.append(dict(kind=kind,initial=initial,final=final,expected=expected,corrected=kind in FIX,restored=restored,historical=historical,pending_inert=pending_inert,archive_ok=archive_ok,stale_blocked=stale_blocked,closed=closed,chain_valid=valid,audit_events=k.anchor()[0],correct=ok));k.db.close()
 return {'fixture_seed':root.name,'cases':results,'correct':sum(x['correct'] for x in results),'corrected':sum(x['corrected'] for x in results),'restored':sum(x['restored'] for x in results),'closed':sum(len(x['closed']) for x in results),'audit_events':sum(x['audit_events'] for x in results),'live_actions':0}
if __name__=='__main__':print(json.dumps(run(Path(sys.argv[1])),indent=2,ensure_ascii=False))
