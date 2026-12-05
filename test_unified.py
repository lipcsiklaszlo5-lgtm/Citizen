import pytest,json
from citizen import Rejected
from benchmark_unified import make, BASE, simulate
from discovery import run
from pathlib import Path

def close_all(u,t=BASE):
 while True:
  offers=u.offer('c',t,strategy='priority')
  if not offers:return t
  for jid,_ in offers:
   org=u._job(jid)['org'];u.accept(org,'c',jid,t);u.close(org,'r',jid,'independent review',t+1)
  t+=2

def test_receipt_requires_all_dependencies():
 k,u,d,f,c,x=make();iid=u.report('tourism','c','p',['pump_inspect','reopen_review'],'pool',BASE)
 assert x.reconcile('tourism','r',BASE)==[]
 (j,_),=u.offer('c',BASE);u.accept('tourism','c',j,BASE);u.close('tourism','r',j,'verified',BASE+1)
 assert not x.reconcile('tourism','r',BASE+1)
 t=close_all(u,BASE+1);[r]=x.reconcile('tourism','r',t);assert r['incident']==iid and r['jobs']==2 and r['upstream_resolution']=='not_certified'
 assert k.verify()

def test_receipt_idempotent_and_scoped():
 k,u,d,f,c,x=make();u.report('maintenance','c','r',['routine'],'depot',BASE);t=close_all(u)
 assert len(x.reconcile('maintenance','r',t))==1;h=k.anchor();assert not x.reconcile('maintenance','r',t) and h==k.anchor()
 assert x.receipts('tourism','r')==[]
 with pytest.raises(Rejected):x.receipts('maintenance','c')
 with pytest.raises(Rejected):x.reconcile('maintenance','c',t)

def test_future_completion_not_receipted():
 k,u,d,f,c,x=make();u.report('maintenance','c','r',['routine'],'depot',BASE);t=close_all(u)
 assert not x.reconcile('maintenance','r',BASE);assert len(x.reconcile('maintenance','r',t))==1

def test_evidence_stays_unresolved():
 k,u,d,f,c,x=make();case=run(Path('fixtures_v07/1731/input'))['cases'][0];org=case['records'][0]['org'];tid=c.ingest(org,'c',[case],BASE)[0];u.from_evidence(org,'c',tid,BASE);t=close_all(u)
 assert c._task(org,tid)['state']=='open';[r]=x.reconcile(org,'r',t);assert r['upstream_resolution']=='not_certified' and r['source_current_at_receipt']
 assert c._task(org,tid)['state']=='open' and k.verify()

def test_superseded_evidence_not_certified():
 k,u,d,f,c,x=make();case=run(Path('fixtures_v07/1731/input'))['cases'][0];org=case['records'][0]['org'];tid=c.ingest(org,'c',[case],BASE)[0];u.from_evidence(org,'c',tid,BASE);t=close_all(u)
 c.assign(org,'c',tid,'r',t);task=c._task(org,tid);c.review(org,'r',tid,task['rev'],'unresolved',{},'unresolved source',t)
 [r]=x.reconcile(org,'r',t);assert not r['source_current_at_receipt'] and r['upstream_resolution']=='not_certified'

def test_overview_checks_receiving_org():
 k,u,d,f,c,x=make();u.report('dispatch','c','r',['light'],'park',BASE);k.actor('dispatch','restricted','director')
 with pytest.raises(Rejected):x.overview('restricted',['dispatch'],BASE)
 assert x.overview('d',['dispatch'],BASE)['dispatch']['source_origins']['manual']['jobs']==1

def test_overview_no_source_payload():
 k,u,d,f,c,x=make();u.report('dispatch','c','r',['light'],'SECRET',BASE);t=close_all(u);x.reconcile('dispatch','r',t)
 assert 'SECRET' not in json.dumps(x.overview('d',['dispatch'],t));assert 'SECRET' not in json.dumps(x.receipts('dispatch','r'))

def test_full_paired_workload():
 cases=run(Path('fixtures_v07/1731/input'))['cases'];a=simulate(58199,320,cases,'silo_priority');b=simulate(58199,320,cases,'pool_priority');assert a['sources']==b['sources'] and a['origins']==b['origins'];assert a['stats']['completed']==b['stats']['completed'];assert a['stats']['receipts']==b['stats']['receipts'];assert b['stats']['shared_assignments']>0
