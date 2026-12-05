import itertools,pytest
from citizen import Rejected
from test_urban import setup as urban_setup
from test_site_intelligence import raw,P
from work import Work
from city_scenario import report,scenario

Q='Szimuláld a városi létesítmények költségvetési változását '+P
SITES={('tourism','bath'):'Bath',('tourism','camp'):'Camp',('maintenance','market'):'Market'}

def make():
 k,u=urban_setup();return k,Work(u,sites=SITES)

def seed(w,omit=(),now=1):
 for (org,site),(budget,cost) in zip(SITES,[(10000,10500),(20000,13000),(10000,9500)]):
  if site not in omit:w.sites.ingest_many(org,'c',site,[(P,raw(site,v={'operating_budget':budget,'operating_cost':cost},org=org))],now)

def test_exact_redistribution():
 k,w=make();seed(w);a=k.anchor();r=report(w,'d',P,1);z=r['scenarios'][2];assert z['total_budget_huf']==36000 and z['historical_cost_huf']==33000 and z['uniform_gap_huf']==2000 and z['pooled_gap_huf']==0;assert z['hypothetical_reallocation_huf']==2000 and k.anchor()==a and not r['transfer_authorized'] and not r['service_quality_proven']

def test_infeasible():
 k,w=make();seed(w);z=report(w,'d',P,1)['scenarios'][3];assert z['total_budget_huf']==32000 and z['pooled_gap_huf']==1000 and z['uniform_gap_huf']==4000

def test_missing_not_zero():
 k,w=make();seed(w,('market',));r=report(w,'d',P,1);assert r['coverage']=={'complete_sites':2,'configured_sites':3} and not r['scenarios'] and r['gaps'][0]['site']=='market'

def test_conflict_blocks():
 k,w=make();seed(w);w.sites.ingest_many('tourism','c','bath',[(P,raw(v={'operating_cost':1}))],2);r=report(w,'d',P,2);assert not r['scenarios'] and r['gaps'][0]['conflicts']==['operating_cost']

def test_future_source_not_used():
 k,w=make();seed(w,now=3);assert report(w,'d',P,2)['coverage']['complete_sites']==0

def test_zero_and_rounding():
 z=scenario([{'org':'o','site':'s','budget_huf':9,'cost_huf':0}],5);assert z['total_budget_huf']==8 and z['pooled_gap_huf']==0

def test_exhaustive_small_integer_optimum():
 for a,b,c,d in itertools.product(range(5),repeat=4):
  rows=[{'org':'o','site':'a','budget_huf':a,'cost_huf':b},{'org':'o','site':'b','budget_huf':c,'cost_huf':d}];z=scenario(rows,0);best=min(max(0,b-x)+max(0,d-(a+c-x)) for x in range(a+c+1));assert z['pooled_gap_huf']==best

def test_work_dot_and_revocation():
 k,w=make();seed(w);t=w.submit('dispatch','d',Q,2);r=w.run('dispatch','d',t,2);assert r['status']=='complete' and r['data']['city_scenario']['scenarios'];wid=w.watch('dispatch','d',Q,1,2);assert len(w.tick(3))==1 and not w.tick(3);w.db.execute("UPDATE actors SET role='reviewer' WHERE org='tourism' AND id='d'");w.db.commit();pytest.raises(Rejected,w.inspect,'dispatch','d',t);assert not w.history('dispatch','d') and not w.tick(4)

def test_work_missing():
 k,w=make();t=w.submit('dispatch','d',Q,1);r=w.run('dispatch','d',t,1);assert r['status']=='needs_input' and not r['data']['city_scenario']['scenarios']

def test_wrong_role():
 k,w=make();pytest.raises(Rejected,w.submit,'dispatch','c',Q,1)

def test_scope_change_blocks_old_result():
 k,w=make();seed(w);t=w.submit('dispatch','d',Q,2);w.run('dispatch','d',t,2);del w.sites.sites[('tourism','camp')];pytest.raises(Rejected,w.inspect,'dispatch','d',t);assert not w.history('dispatch','d')

def test_tampered_source():
 k,w=make();seed(w);w.db.execute("UPDATE site_sources SET raw='altered'");w.db.commit();pytest.raises(Rejected,report,w,'d',P,2)

def test_authenticated_portfolio_scope_and_http(tmp_path):
 import subprocess,sys,urllib.request,urllib.error,re,json
 from work_demo import open_demo,ORGS
 from local_auth import LocalAuth
 db=tmp_path/'secure.db';w=open_demo(db);auth=LocalAuth(w);auth.provision('leader','dispatch','d','Test-long-pass-99');auth.grant('leader','tourism','d');auth.provision('cashier','tourism','c','Test-long-pass-98');w.db.close()
 proc=subprocess.Popen([sys.executable,'work_secure.py','--db',str(db),'serve','--port','0'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 try:
  url=proc.stdout.readline().strip().split()[-1];html=urllib.request.urlopen(url,timeout=10).read().decode();token=re.search("const token='([^']+)'",html)[1];assert 'hospitalityExperiment=false' in html
  def req(action,cookie='',**extra):
   r=urllib.request.Request(url+'/api',data=json.dumps({'action':action,**extra}).encode(),headers={'Content-Type':'application/json','X-Citizen-Token':token,'Cookie':cookie})
   try:
    with urllib.request.urlopen(r,timeout=10) as f:return f.status,json.load(f),f.headers.get('Set-Cookie','').split(';')[0]
   except urllib.error.HTTPError as e:return e.code,json.load(e),''
  status,_,c=req('login',username='leader',password='Test-long-pass-99');assert status==200 and req('submit',c,text=Q)[0]==400
  status,_,c=req('login',username='cashier',password='Test-long-pass-98');assert status==200 and req('hospitality_state',c,site='bath')[0]==400 and req('hospitality_record',c,site='bath')[0]==400 and req('submit',c,text='Ellenőrizd a strand pénztárát!')[0]==400 and req('watch',c,text='Ellenőrizd a strand pénztárát!',interval=5)[0]==400
 finally:proc.terminate();proc.communicate(timeout=10)
 # Provision every required institution, then demonstrate the same server scope check and report.
 w=open_demo(db);auth=LocalAuth(w)
 for org in ORGS:
  if org not in ('dispatch','tourism'):auth.grant('leader',org,'d')
 for org,site in w.sites.sites:w.sites.ingest_many(org,'c',site,[(P,raw(site,v={'operating_budget':1000,'operating_cost':900},org=org))],1)
 w.u.city_scope_guard=auth.city_scope;w.principal_guard=auth.authorize_principal;t=w.submit('dispatch','d',Q,2);assert w.run('dispatch','d',t,2)['data']['city_scenario']['coverage']=={'complete_sites':9,'configured_sites':9};auth.revoke('leader','maintenance');pytest.raises(Rejected,w.inspect,'dispatch','d',t);w.db.close()

def test_parked_work_history_and_schedule(tmp_path):
 from work_demo import open_demo
 w=open_demo(tmp_path/'legacy.db');q='Ellenőrizd a strand pénztárát!';t=w.submit('tourism','c',q,2);w.run('tourism','c',t,2);w.watch('tourism','c',q,1,2)
 w.experimental_hospitality=False;assert not w.history('tourism','c') and not w.tick(3);pytest.raises(Rejected,w.inspect,'tourism','c',t);pytest.raises(Rejected,w.watch,'tourism','c',q,1,3)
 w.experimental_hospitality=True;assert w.inspect('tourism','c',t)['result'] and len(w.tick(3))==1;w.db.close()
