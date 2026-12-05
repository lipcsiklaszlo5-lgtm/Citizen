import json
from pathlib import Path
from citizen import Kernel, Rejected, digest
from nyirbator_reference import load,install_public
from urban import UrbanOps
from unified import UnifiedCity
from security_ops import SecurityOps
P=Path(__file__).parent

def reference():
 p=json.loads((P/'security_public.json').read_text());base=load();ids={o['id'] for o in base['organizations']}|{o['id'] for o in p['public_functions']}
 if p['mode']!='reference_only' or sum(p['metrics']['counts'].values())!=p['metrics']['total']:raise Rejected('reference integrity')
 for x in p['public_functions']:
  if x['parent'] and x['parent'] not in ids or x['source'] not in p['sources']:raise Rejected('provenance')
 for x in p['workflow_candidates']:
  if x['status']!='review_only' or not x['missing'] or x['source'] not in p['sources']:raise Rejected('activation')
 return p

def demo(*, contract_review=False):
 p=reference();k=Kernel();install_public(k,load());k.db.execute('CREATE TABLE security_reference(body TEXT,hash TEXT)')
 with k.db:
  k.db.execute('INSERT INTO security_reference VALUES(?,?)',(json.dumps(p,ensure_ascii=False),digest(p)));k._append('city','security_reference:'+digest(p),{'kind':'public_reference','hash':digest(p),'not_authority':True})
 spec=json.loads((P/'nyirbator.json').read_text());orgs=['dispatch','maintenance','tourism','security_provider','public_safety']
 for o in orgs:
  k.install(o,spec)
  for a,r in [('c','coordinator'),('r','reviewer'),('d','director')]:k.actor(o,a,r)
 for a,r in [('g1','guard'),('g2','guard'),('holder','recipient'),('other','recipient')]:k.actor('security_provider',a,r)
 routes={('security_provider','security_maintenance'):('maintenance','tech',3,240),('dispatch','municipal_review'):('public_safety','review',3,120),('dispatch','municipal_cleanup'):('maintenance','tech',2,480)}
 resources={'tech':('maintenance',{'tech'},{'maintenance'}),'review':('public_safety',{'review'},{'public_safety'})}
 if contract_review:
  routes['tourism','contract_review']=('tourism','finance_review',2,480)
  resources['finance']=('tourism',{'finance_review'},{'tourism'})
 u=UrbanOps(k,routes,resources,shared_sites={('security_provider','maintenance','demo-facility'),('dispatch','public_safety','demo-public'),('dispatch','maintenance','demo-public')})
 a={('security_provider',i):{'demo-facility'} for i in ('g1','g2','holder','other','c','r')};a['dispatch','c']={'demo-public'}
 sec=SecurityOps(u,a);sec.seed('security_provider','demo-facility','demo-key','g1')
 return k,u,sec,UnifiedCity(u)

def run(n=100):
 k,u,s,x=demo();org='security_provider';site='demo-facility';guard='g1';blocked=0
 for i in range(n):
  t=i*10;pid=s.propose(org,guard,site,'demo-key','holder','issue',t)
  try:s.confirm(org,'other',pid,t+1)
  except Rejected:blocked+=1
  s.confirm(org,'holder',pid,t+1)
  try:s.propose(org,guard,site,'demo-key','other','issue',t+2)
  except Rejected:blocked+=1
  rid=s.propose(org,guard,site,'demo-key','holder','return',t+3);s.confirm(org,'holder',rid,t+4)
  s.note(org,guard,site,f'm{i}','maintenance','synthetic private reference',t+5);s.route(org,'c',site,f'm{i}',t+5)
  s.note('dispatch','c','demo-public',f'w{i}','waste','synthetic restricted reference',t+5);s.route('dispatch','c','demo-public',f'w{i}',t+5)
  new='g2' if guard=='g1' else 'g1';h=s.propose_handover(org,guard,new,site,t+6);s.confirm_handover(org,new,h,t+7);guard=new
 now=n*10;closed=0
 while True:
  offers=u.offer('c',now)
  if not offers:break
  for tid,_ in offers:
   j=u._job(tid);u.accept(j['org'],'c',tid,now);u.close(j['org'],'r',tid,'synthetic completion',now+1);closed+=1
  now+=1
 receipts=sum(len(x.reconcile(o,'r',now)) for o in (org,'dispatch'))
 return {'synthetic':True,'custody_cycles':n,'blocked_attempts':blocked,'handovers':n,'source_incidents':2*n,'closed_tasks':closed,'receipts':receipts,'audit_events':k.anchor()[0],'chain_valid':k.verify(),'remaining_jobs':k.db.execute("SELECT count(*) FROM urban_jobs WHERE state!='closed'").fetchone()[0],'live_actions':0,'llm_calls':0}
if __name__=='__main__':print(json.dumps(run(),indent=2))
