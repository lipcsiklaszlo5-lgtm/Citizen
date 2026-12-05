import copy,pytest
from citizen import Kernel,Rejected
from nyirbator_reference import load,validate,install_public,public_summary,make_demo,run

def test_exact_totals():
 p=public_summary(load());assert p['arrears_increase_huf']==7728013 and p['budget_total_huf']==11522671823 and p['live_balance'] is None

def test_current_tourism_not_vfm():
 p=load();assert {f['operator'] for f in p['facilities'] if f['id'] in ('bath','camp','visitor')}=={'tourism'}

def test_five_published_sites():
 assert sum(f['operator']=='maintenance' for f in load()['facilities'])==5

def test_missing_sources_rejected():
 p=load();p['metrics'][0]['source']='missing';pytest.raises(Rejected,validate,p)

def test_wrong_total_rejected():
 p=load();p['metrics'][0]['value']+=1;pytest.raises(Rejected,validate,p)

def test_unknown_owner_rejected():
 p=load();p['facilities'][0]['operator']='not-listed';pytest.raises(Rejected,validate,p)

def test_no_automatic_activation():
 p=load();p['processes'][0]['activation']='active';pytest.raises(Rejected,validate,p)

def test_public_only_readonly():
 k=Kernel();install_public(k,load());assert not k.db.execute('SELECT * FROM actors').fetchall();assert not k.db.execute('SELECT * FROM objects').fetchall();assert not k.db.execute('SELECT * FROM models').fetchall();assert k.verify()

def test_profile_update_requires_review():
 k=Kernel();p=load();install_public(k,p);a=k.anchor();install_public(k,p);assert k.anchor()==a;p['notes'].append('changed');pytest.raises(Rejected,install_public,k,p)

def test_no_public_meter_data_invented():
 p=load();assert 'meter_inventory' in next(x for x in p['processes'] if x['id']=='weekly_meters')['missing'];assert all('demo' not in f['id'] for f in p['facilities'])

def test_draft_not_authority():
 p=load();assert all('current_adopted_szmsz' in x['missing'] and x['activation']=='review_only' for x in p['processes'] if x['source']=='szmsz_draft')

def test_no_unauthorized_route():
 k,u,d,f,x,orgs=make_demo(load());pytest.raises(Rejected,u.report,'kindergarten','c','x',['arrears_reconcile'],'kindergarten_site',0)

def test_independent_approval_and_dependencies():
 k,u,d,f,x,orgs=make_demo(load());a=d.ingest('dispatch','c','w','Illegális hulladék van itt.','depot','demo-waste',0,episode='demo-w');assert a['state']=='routed';offers=u.offer('c',0);assert len(offers)==1;tid,_=offers[0];assert u._job(tid)['category']=='waste_check';u.accept('maintenance','c',tid,0);pytest.raises(Rejected,u.close,'maintenance','c',tid,'evidence',1);u.close('maintenance','r',tid,'demo',1);offers=u.offer('c',1);assert len(offers)==1 and u._job(offers[0][0])['category']=='waste_remove';assert k.verify()

def test_full_demo():
 a=run();assert a['public']['live_jobs_authorized']==0 and a['demo']['synthetic'] and a['demo']['chain_valid'];assert a['demo']['jobs_closed']==9 and a['demo']['receipts']==8 and set(a['demo']['origins'])=={'dispatch','facility','manual','prediction'}
