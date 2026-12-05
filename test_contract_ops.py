import pytest
from citizen import Rejected
from contract_ops import ContractOps,charge
from nyirbator_security import demo
P='security_provider'; C='tourism'

def setup():
 k,u,s,x=demo(contract_review=True);m=ContractOps(u)
 m.provision({'id':'demo','provider':P,'client':C,'rate':3600,'mode':'sandbox','windows':[{'site':'synthetic-A','start':0,'end':60},{'site':'synthetic-B','start':0,'end':60}]})
 return k,u,x,m

def add(m,id='a',site='synthetic-A',worker='g1',start=0,end=60,confirm=True):
 m.claim(P,'c','demo',dict(id=id,site=site,worker=worker,start=start,end=end,evidence='synthetic attendance reference'),60)
 if confirm:m.confirm(C,'r','demo',id,61)

def invoice(m,minutes=120,amount=7200):return m.reconcile(C,'c','demo',dict(ref='demo-invoice',minutes=minutes,amount=amount),62)

def test_clean():
 k,u,x,m=setup();add(m);add(m,'b','synthetic-B','g2');r=invoice(m);assert r['status']=='consistent_not_approved' and r['confirmed_coverage_minutes']==120 and not r['payment_authorized'] and k.verify()

def test_gap():
 k,u,x,m=setup();add(m,end=30);add(m,'b','synthetic-B','g2');r=invoice(m,90,5400);assert r['missing_minutes']==30 and 'coverage_gap' in r['issues']

def test_overlap_worker():
 k,u,x,m=setup();add(m);add(m,'b','synthetic-B','g1');assert invoice(m)['worker_overlap_pairs']==1

def test_duplicate_site():
 k,u,x,m=setup();add(m);add(m,'b','synthetic-A','g2');r=invoice(m);assert r['duplicate_confirmed_minutes']==60 and r['confirmed_coverage_minutes']==60

def test_unconfirmed():
 k,u,x,m=setup();add(m,confirm=False);add(m,'b','synthetic-B','g2');assert 'unconfirmed_claim' in invoice(m)['issues']

def test_amount():
 k,u,x,m=setup();add(m);add(m,'b','synthetic-B','g2');assert invoice(m,120,7300)['difference_huf']==100

def test_minutes():
 k,u,x,m=setup();add(m);add(m,'b','synthetic-B','g2');assert 'invoice_minutes_mismatch' in invoice(m,121)['issues']

def test_invoice_replay():
 k,u,x,m=setup();r=invoice(m,0,0);a=k.anchor();assert invoice(m,0,0)==r and k.anchor()==a

def test_frozen():
 k,u,x,m=setup();invoice(m,0,0);pytest.raises(Rejected,add,m);pytest.raises(Rejected,invoice,m,0,1)

@pytest.mark.parametrize('org,actor',[(P,'r'),(C,'c'),('dispatch','r')])
def test_confirmation_scope(org,actor):
 k,u,x,m=setup();add(m,confirm=False);a=k.anchor();pytest.raises(Rejected,m.confirm,org,actor,'demo','a',61);assert k.anchor()==a

@pytest.mark.parametrize('start,end', [(-1,30),(10,10),(0,61),(False,50)])
def test_invalid_interval(start,end):
 k,u,x,m=setup();pytest.raises(Rejected,add,m,start=start,end=end)

def test_early_invoice():
 k,u,x,m=setup();pytest.raises(Rejected,m.reconcile,C,'c','demo',dict(ref='x',minutes=0,amount=0),59)

def test_route_and_receipt():
 k,u,x,m=setup();r=invoice(m,0,0);assert r['incident'];tid,res=u.offer('c',62)[0];assert res=='finance';u.accept(C,'c',tid,62);u.close(C,'r',tid,'synthetic reviewed',63);assert x.reconcile(C,'r',63)[0]['upstream_resolution']=='not_certified';assert k.verify()

def test_forgery():
 k,u,x,m=setup();pytest.raises(Rejected,u.report,C,'c','fake',['contract_review'],'restricted',0)

def test_rounding():assert charge(1,90)==2 and charge(1,89)==1

def test_split_shifts():
 k,u,x,m=setup();add(m,end=30);add(m,'b','synthetic-A','g1',30,60);add(m,'c','synthetic-B','g2');assert invoice(m)['status']=='consistent_not_approved'

def provision_other(m):
 m.provision({'id':'other','provider':P,'client':C,'rate':3600,'mode':'sandbox','windows':[{'site':'synthetic-C','start':0,'end':60}]})

def test_frozen_cross_contract_conflict():
 k,u,x,m=setup();provision_other(m);add(m);invoice(m,60,3600);pytest.raises(Rejected,m.claim,P,'c','other',dict(id='other-a',site='synthetic-C',worker='g1',start=0,end=60,evidence='test'),63)

def test_duplicate_invoice():
 k,u,x,m=setup();provision_other(m);invoice(m,0,0);pytest.raises(Rejected,m.reconcile,C,'c','other',dict(ref='demo-invoice',minutes=0,amount=0),63)

def test_cross_contract_overlap():
 k,u,x,m=setup();provision_other(m);add(m);m.claim(P,'c','other',dict(id='other-a',site='synthetic-C',worker='g1',start=0,end=60,evidence='test'),60);assert invoice(m,60,3600)['worker_overlap_pairs']==1
