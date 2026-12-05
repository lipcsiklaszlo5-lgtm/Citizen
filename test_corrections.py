import pytest, hashlib
from citizen import Rejected,digest
from corrections import CorrectionOps,source
from test_analyst import raw,O,P,add
from test_strategic import setup
from test_mixed_metrics import ROOT


def current(s):
 return s.a.data.db.execute('SELECT id FROM analyst_batches WHERE org=? AND period=?',(O,P)).fetchone()[0]

def replacement(energy=2600, budget=15000):
 return raw([('operating_cost','HUF',11000),('energy_cost','HUF',energy),('maintenance_cost','HUF',1000),('operating_budget','HUF',budget),('receivables','HUF',1000000)])

def propose(s,old=None,energy=2600,now=3):
 return CorrectionOps(s.a.data).propose(O,'c',P,old or current(s),replacement(energy),'.csv','corrected source',now)

def snap(s,now=10):return s.a.data.snapshot(O,'c',P,now)

def test_pending_no_effect():
 k,u,s,a=setup();before=snap(s);pid=propose(s);assert snap(s)==before;assert CorrectionOps(s.a.data).inspect(O,'r',pid)['replacement_raw']==replacement();assert k.verify()

def test_replace_and_history():
 k,u,s,a=setup();old=current(s);before=snap(s,3);c=CorrectionOps(s.a.data);pid=propose(s);new=c.approve(O,'r',pid,4);after=snap(s);assert after['facts']['energy_cost']['value']==2600 and len(after['batches'])==1 and after['corrections'][0]['old']==old and snap(s,3)==before;assert source(s.a.data,O,'r',old)['raw'] and source(s.a.data,O,'r',new)['raw']==replacement();assert k.verify()

def test_repeated_approval():
 k,u,s,a=setup();c=CorrectionOps(s.a.data);p=propose(s);n=c.approve(O,'r',p,4);anchor=k.anchor();assert c.approve(O,'r',p,5)==n and k.anchor()==anchor

def test_chain():
 k,u,s,a=setup();c=CorrectionOps(s.a.data);old=current(s);n=c.approve(O,'r',propose(s),4);n2=c.approve(O,'r',propose(s,n,2700,5),6);assert len(snap(s)['corrections'])==2 and snap(s,5)['facts']['energy_cost']['value']==2600 and snap(s)['facts']['energy_cost']['value']==2700;assert source(s.a.data,O,'c',old)['raw'] and n2!=n and k.verify()

@pytest.mark.parametrize('actor',['c','d','g1'])
def test_forbidden_approve(actor):
 k,u,s,a=setup();p=propose(s);pytest.raises(Rejected,CorrectionOps(s.a.data).approve,O,actor,p,4)

@pytest.mark.parametrize('actor',['r','d','g1'])
def test_forbidden_propose(actor):
 k,u,s,a=setup();pytest.raises(Rejected,CorrectionOps(s.a.data).propose,O,actor,P,current(s),replacement(),'.csv','reason',3)

def test_foreign_org():
 k,u,s,a=setup();p=propose(s);c=CorrectionOps(s.a.data);pytest.raises(Rejected,c.approve,'maintenance','r',p,4);pytest.raises(Rejected,c.inspect,'maintenance','r',p);pytest.raises(Rejected,source,s.a.data,'maintenance','r',current(s))

@pytest.mark.parametrize('when',[1,3])
def test_backdated_approval(when):
 k,u,s,a=setup();p=propose(s);pytest.raises(Rejected,CorrectionOps(s.a.data).approve,O,'r',p,when)

def test_stale_pending():
 k,u,s,a=setup();p=propose(s);add(s.a,[('security_required','minute',100)],now=4);pytest.raises(Rejected,CorrectionOps(s.a.data).approve,O,'r',p,5);assert snap(s)['facts']['energy_cost']['value']==2500

def test_competing():
 k,u,s,a=setup();p=propose(s);q=propose(s,energy=2700);c=CorrectionOps(s.a.data);c.approve(O,'r',p,4);pytest.raises(Rejected,c.approve,O,'r',q,5)

@pytest.mark.parametrize('bad',[b'broken',raw([('energy_cost','EUR',100)]),raw([('energy_cost','HUF',100)]),replacement()+b'\ntourism;2026-11;energy_cost;HUF;999'])
def test_bad_replacement(bad):
 k,u,s,a=setup();pytest.raises(Rejected,CorrectionOps(s.a.data).propose,O,'c',P,current(s),bad,'.csv','reason',3)

def test_stale_strategic():
 k,u,s,a=setup();rid,_=s.propose(O,'c',P,a,2);c=CorrectionOps(s.a.data);c.approve(O,'r',propose(s),4);pytest.raises(Rejected,s.approve_review,O,'r',rid,5);new,d=s.propose(O,'c',P,a,5);assert new!=rid and s.approve_review(O,'r',new,6) and k.verify()

def test_prior_period_invalidates_plan():
 k,u,s,a=setup();rid,_=s.propose(O,'c',P,a,2);period='2026-10';old=s.a.data.db.execute('SELECT id FROM analyst_batches WHERE period=?',(period,)).fetchone()[0];c=CorrectionOps(s.a.data);p=c.propose(O,'c',period,old,raw([('operating_cost','HUF',10000),('energy_cost','HUF',2200),('maintenance_cost','HUF',1000)],period=period),'.csv','prior corrected',3);c.approve(O,'r',p,4);pytest.raises(Rejected,s.approve_review,O,'r',rid,5)

def test_bad_pdf_recovery():
 k,u,s,a=setup();d=s.a.data;old=d.ingest_document(O,'c',P,b'broken pdf','.pdf',2);assert snap(s)['issues'];p=ROOT/'clean'/'security.pdf';c=CorrectionOps(d);pid=c.propose(O,'c',P,old,p.read_bytes(),'.pdf','re-exported PDF',3);n=c.approve(O,'r',pid,4);assert not snap(s)['issues'] and source(d,O,'r',old)['raw']==b'broken pdf' and source(d,O,'r',n)['raw']==p.read_bytes()

def test_reimport_retired():
 k,u,s,a=setup();d=s.a.data;old=current(s);old_raw=source(d,O,'c',old)['raw'];c=CorrectionOps(d);c.approve(O,'r',propose(s),4);assert d.ingest_csv(O,'c',P,old_raw,5)==old;assert snap(s)['facts']['energy_cost']['value']==2600;pytest.raises(Rejected,d.ingest_document,O,'c',P,old_raw,'.csv',6)

def test_replacement_archive_tamper():
 k,u,s,a=setup();c=CorrectionOps(s.a.data);p=propose(s);u.db.execute('UPDATE analyst_correction_proposals SET raw=?',(b'tampered',));u.db.commit();pytest.raises(Rejected,c.approve,O,'r',p,4)

def test_old_archive_tamper():
 k,u,s,a=setup();old=current(s);u.db.execute('UPDATE analyst_source_bytes SET raw=? WHERE id=?',(b'tampered',old));u.db.commit();pytest.raises(Rejected,source,s.a.data,O,'c',old)

def test_legacy_missing_original():
 k,u,s,a=setup();old=current(s);u.db.execute('DELETE FROM analyst_source_bytes WHERE id=?',(old,));u.db.commit();assert source(s.a.data,O,'r',old)['raw'] is None;c=CorrectionOps(s.a.data);assert c.approve(O,'r',propose(s),4) and k.verify()

def test_other_conflict_remains():
 k,u,s,a=setup();old=current(s);add(s.a,[('energy_cost','HUF',9000)],now=2);c=CorrectionOps(s.a.data);c.approve(O,'r',propose(s,old),4);assert 'energy_cost' in snap(s)['conflicts']

def test_failed_write_rolls_back(monkeypatch):
 k,u,s,a=setup();c=CorrectionOps(s.a.data);p=propose(s);old=k.anchor();orig=k._append
 def fail(org,req,body):
  if req.startswith('analyst:correction:approved:'):raise RuntimeError('simulated failure')
  return orig(org,req,body)
 monkeypatch.setattr(k,'_append',fail);pytest.raises(RuntimeError,c.approve,O,'r',p,4);assert k.anchor()==old and snap(s)['facts']['energy_cost']['value']==2500 and k.verify()

def test_deleted_replacement_detected():
 k,u,s,a=setup();c=CorrectionOps(s.a.data);n=c.approve(O,'r',propose(s),4);u.db.execute('DELETE FROM analyst_batches WHERE id=?',(n,));u.db.commit();pytest.raises(Rejected,snap,s)

def test_backdated_strategy_rejected():
 k,u,s,a=setup();rid,_=s.propose(O,'c',P,a,2);c=CorrectionOps(s.a.data);c.approve(O,'r',propose(s),4);pytest.raises(Rejected,s.approve_review,O,'r',rid,3)

def test_impacted_queued_and_pending():
 k,u,s,a=setup();rid,_=s.propose(O,'c',P,a,2);iid=s.approve_review(O,'r',rid,2);a['basis']='another scenario';rid2,_=s.propose(O,'c',P,a,2);c=CorrectionOps(s.a.data);p=propose(s);c.approve(O,'r',p,4);impact={r['id']:r for r in c.affected_reviews(O,'r',p)};assert impact[rid]['incident']==iid and impact[rid]['status']=='recheck_queued_review' and impact[rid2]['status']=='superseded_inputs';assert s.approve_review(O,'r',rid,5)==iid;assert k.verify()

def test_analyst_review_impact():
 k,u,s,a=setup();r=s.a.report(O,'c',P,2);h=digest(r);iid=s.a.queue_finance_review(O,'c',h,P,2);c=CorrectionOps(s.a.data);p=propose(s);c.approve(O,'r',p,4);assert any(x['id']==h and x['incident']==iid for x in c.affected_reviews(O,'r',p))
