import pytest
from citizen import Rejected,digest
from analyst import DataEngineer,BusinessAnalyst
from nyirbator_security import demo
from contract_ops import ContractOps

P='2026-11'; O='tourism'
def setup():
 k,u,*_=demo(contract_review=True);return k,u,BusinessAnalyst(u)
def raw(rows,org=O,period=P):
 return ('org;period;metric;unit;value\n'+'\n'.join(f'{org};{period};{m};{unit};{v}' for m,unit,v in rows)).encode()
def add(a,rows,period=P,org=O,now=1):return a.data.ingest_csv(org,'c',period,raw(rows,org,period),now)
def report(a,org=O,now=2):return a.report(org,'c',P,now)
def kinds(r):return {f['kind'] for f in r['findings']}

def test_data_dedup():
 k,u,a=setup();r=[('energy_cost','HUF',100)];assert add(a,r)==add(a,r);assert len(report(a)['current']['batches'])==1 and k.verify()
def test_duplicate_rows():
 k,u,a=setup();add(a,[('energy_cost','HUF',100)]*2);assert report(a)['current']['duplicates']==1

def test_source_locator():
 k,u,a=setup();add(a,[('energy_cost','HUF',100)]);f=report(a)['current']['facts']['energy_cost'];assert f['sources'][0]['row']==2 and len(f['sources'][0]['sha256'])==64 and f['status']=='unverified_import'
def test_conflicting_files():
 k,u,a=setup();add(a,[('energy_cost','HUF',100)]);add(a,[('energy_cost','HUF',200)]);r=report(a);assert 'energy_cost' in r['current']['conflicts'] and 'energy_cost' not in r['current']['facts'] and 'data_quality_review' in kinds(r)
@pytest.mark.parametrize('bad',[('energy_cost','EUR',50),('energy_cost','HUF','-1'),('energy_cost','HUF','1.2'),('unknown','HUF',10)])
def test_bad_row(bad):
 k,u,a=setup();add(a,[bad,('operating_cost','HUF',200),('operating_budget','HUF',100)]);r=report(a);assert 'data_quality_review' in kinds(r) and 'budget_review' not in kinds(r)
def test_wrong_scope():
 k,u,a=setup();a.data.ingest_csv(O,'c',P,raw([('energy_cost','HUF',100)],'maintenance'),1);assert not report(a)['current']['facts']
def test_role():
 k,u,a=setup();pytest.raises(Rejected,a.data.ingest_csv,O,'g1',P,b'',1);pytest.raises(Rejected,a.report,O,'g1',P,2)
def test_missing_not_zero():
 k,u,a=setup();add(a,[('security_required','minute',100)]);assert 'security_coverage_review' not in kinds(report(a))
def test_period_change():
 k,u,a=setup();add(a,[('energy_cost','HUF',100)],'2026-10');add(a,[('energy_cost','HUF',120)]);assert 'increase_review' in kinds(report(a))
def test_no_zero_division():
 k,u,a=setup();add(a,[('energy_cost','HUF',0)],'2026-10');add(a,[('energy_cost','HUF',120)]);assert 'increase_review' not in kinds(report(a))
def test_budget_and_review():
 k,u,a=setup();add(a,[('operating_cost','HUF',120),('operating_budget','HUF',100)]);r=report(a);assert 'budget_review' in kinds(r) and not r['payment_authorized'];i=a.queue_finance_review(O,'c',digest(r),P,2);assert a.queue_finance_review(O,'c',digest(r),P,2)==i and k.verify();assert u.db.execute('SELECT count(*) FROM analyst_reviews').fetchone()[0]==1

def test_stale_plan():
 k,u,a=setup();add(a,[('operating_cost','HUF',120),('operating_budget','HUF',100)]);r=report(a);add(a,[('operating_cost','HUF',90)]);pytest.raises(Rejected,a.queue_finance_review,O,'c',digest(r),P,2)
def test_no_route():
 k,u,a=setup();add(a,[('operating_cost','HUF',120),('operating_budget','HUF',100)],org='maintenance');r=report(a,'maintenance');pytest.raises(Rejected,a.queue_finance_review,'maintenance','c',digest(r),P,2)
def test_no_financial_finding():
 k,u,a=setup();r=report(a);pytest.raises(Rejected,a.queue_finance_review,O,'c',digest(r),P,2)
def test_scope_separation():
 k,u,a=setup();add(a,[('energy_cost','HUF',100)]);assert not report(a,'maintenance')['current']['facts']
def test_security_minutes():
 k,u,a=setup();add(a,[('security_required','minute',100),('security_verified','minute',90)]);assert next(f for f in report(a)['findings'] if f['kind']=='security_coverage_review')['difference_minutes']==10

def test_existing_contract():
 k,u,a=setup();c=ContractOps(u);c.provision({'id':'demo','provider':'security_provider','client':O,'rate':3500,'mode':'sandbox','windows':[{'site':'demo','start':0,'end':60}]});r=report(a);assert 'contract_reconciliation_review' in kinds(r) and r['current_ops']['reserve_huf']==3500 and not report(a,'dispatch')['current_ops']['contract_count']
def test_existing_backlog():
 k,u,a=setup();u._submit('dispatch','c','sample',['municipal_review'],'demo-public',0,'sandbox');u.db.commit();assert 'operational_backlog_review' in kinds(report(a,'public_safety',121));assert 'operational_backlog_review' not in kinds(report(a,'dispatch',121))
def test_tamper():
 k,u,a=setup();add(a,[('energy_cost','HUF',100)]);u.db.execute("UPDATE analyst_batches SET body='{}'");pytest.raises(Rejected,report,a)
def test_future_batch():
 k,u,a=setup();add(a,[('energy_cost','HUF',100)],now=3);assert not report(a)['current']['facts']
