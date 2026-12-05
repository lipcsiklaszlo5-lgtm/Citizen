import json,re,subprocess,sys,urllib.request,urllib.error,sqlite3,time
import pytest
from citizen import Rejected
from local_auth import LocalAuth,AuthDenied
from work_demo import open_demo,ORGS
from city_capacity import COMMAND
PW='test-only-long-password'
@pytest.fixture
def env(tmp_path):
 w=open_demo(tmp_path/'a.db');wall=[1000];clock=[0];a=LocalAuth(w,lambda:clock[0],lambda:wall[0]);a.provision('alice','tourism','c',PW);w.principal_guard=a.authorize_principal;w.u.city_scope_guard=a.city_scope
 yield a,w,wall,clock
 w.db.close()

def test_scope_switch(env):
 a,w,_,_=env;a.grant('alice','maintenance','r');t,i=a.login('alice',PW);assert i['org']=='tourism';assert a.switch(t,'maintenance')['role']=='reviewer';assert a.resolve(t)['actor']=='r';assert a.switch(t,'tourism')==i;assert w.k.verify()

def test_foreign_membership(env):
 a,w,_,_=env;a.provision('bob','maintenance','c',PW);t,_=a.login('alice',PW)
 with pytest.raises(Rejected):a.switch(t,'maintenance')
 assert a.resolve(t)['org']=='tourism'

@pytest.mark.parametrize('expires',[0,1000,True,1000.5,'1001'])
def test_invalid_expiry(env,expires):
 a,*_=env
 with pytest.raises(Rejected):a.grant('alice','maintenance','r',expires)

def test_expiry_boundary_and_restart(env):
 a,w,wall,clock=env;a.grant('alice','maintenance','c',1005);t,_=a.login('alice',PW);a.switch(t,'maintenance');wall[0]=1004;assert a.resolve(t);wall[0]=1005
 with pytest.raises(AuthDenied):a.resolve(t)
 with pytest.raises(Rejected):a.authorize_principal('maintenance','c')
 b=LocalAuth(w,lambda:clock[0],lambda:wall[0]);assert [m['org'] for m in b.memberships('alice')]==['tourism'];assert b.login('alice',PW)[1]['org']=='tourism'

def test_revocation_is_durable_and_not_reassignable(env):
 a,w,_,_=env;a.grant('alice','maintenance','c');a.revoke('alice','maintenance');anchor=w.k.anchor();a.revoke('alice','maintenance');assert w.k.anchor()==anchor
 with pytest.raises(Rejected):a.provision('bob','maintenance','c',PW)
 with pytest.raises(Rejected):a.grant('alice','maintenance','c')
 assert w.k.verify()

def test_exclusive_assignment(env):
 a,*_=env;a.provision('bob','maintenance','r',PW)
 with pytest.raises(Rejected):a.grant('alice','maintenance','r')
 a.grant('alice','maintenance','c')
 with pytest.raises(Rejected):a.provision('charlie','maintenance','c',PW)
 with pytest.raises(Rejected):a.grant('bob','tourism','c')

def test_expired_dot_and_primary_continues(env):
 a,w,wall,_=env;a.grant('alice','maintenance','c',1005);x=w.watch('tourism','c','Mutasd a feladatokat',1,2);y=w.watch('maintenance','c','Mutasd a feladatokat',1,2);assert len(w.tick(3))==2;wall[0]=1005;assert len(w.tick(4))==1;assert w.db.execute('SELECT count(*) FROM work_watch_runs WHERE watch=?',(y,)).fetchone()[0]==1

def test_role_change_secondary(env):
 a,w,_,_=env;a.grant('alice','maintenance','r');t,_=a.login('alice',PW);a.switch(t,'maintenance');w.db.execute("UPDATE actors SET role='director' WHERE org='maintenance' AND id='r'");w.db.commit()
 with pytest.raises(AuthDenied):a.resolve(t)
 assert len(a.memberships('alice'))==1

def test_disabled_all_scopes(env):
 a,w,_,_=env;a.grant('alice','maintenance','c');t,_=a.login('alice',PW);a.switch(t,'maintenance');a.disable('alice');assert not a.memberships('alice')
 with pytest.raises(AuthDenied):a.resolve(t)
 with pytest.raises(Rejected):a.authorize_principal('maintenance','c')

def test_scope_requires_same_account_and_revokes_old_result(env):
 a,w,_,_=env;a.provision('director','dispatch','d',PW)
 for o in ORGS:
  if o not in ('dispatch','maintenance'):a.grant('director',o,'d')
 with pytest.raises(Rejected):w.submit('dispatch','d',COMMAND,2)
 a.grant('director','maintenance','d');t=w.submit('dispatch','d',COMMAND,2);assert w.run('dispatch','d',t,2)['data']['city_capacity']['open_count']==3
 w.watch('dispatch','d',COMMAND,1,2);a.revoke('director','maintenance')
 assert not w.history('dispatch','d') and not w.tick(3)
 with pytest.raises(Rejected):w.inspect('dispatch','d',t)
 assert w.k.verify()

def test_independent_directors_not_same_person(env):
 a,w,_,_=env
 for i,o in enumerate(ORGS):a.provision('director'+str(i),o,'d',PW)
 with pytest.raises(Rejected):w.submit('dispatch','d',COMMAND,2)

def test_switch_retains_absolute_timeout(env):
 a,w,wall,clock=env;a.grant('alice','maintenance','r');t,_=a.login('alice',PW)
 for n in range(1000,28800,1000):clock[0]=n;a.switch(t,'maintenance' if n%2000 else 'tourism')
 clock[0]=28800
 with pytest.raises(AuthDenied):a.resolve(t)

def test_http_switch(tmp_path):
 p=tmp_path/'a.db';w=open_demo(p);a=LocalAuth(w);a.provision('alice','tourism','c',PW);a.grant('alice','maintenance','r');w.db.close()
 proc=subprocess.Popen([sys.executable,'work_secure.py','--db',str(p),'serve','--port','0'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 try:
  url=proc.stdout.readline().strip().split()[-1];html=urllib.request.urlopen(url,timeout=10).read().decode();token=re.search("const token='([^']+)'",html)[1];cookie=''
  def req(action,**data):
   nonlocal cookie
   q=urllib.request.Request(url+'/api',data=json.dumps({'action':action,**data}).encode(),headers={'Content-Type':'application/json','X-Citizen-Token':token,'Cookie':cookie})
   try:r=urllib.request.urlopen(q,timeout=10)
   except urllib.error.HTTPError as e:r=e
   with r:
    if r.headers.get('Set-Cookie'):cookie=r.headers['Set-Cookie'].split(';')[0]
    return r.status,json.load(r)
  assert req('login',username='alice',password=PW)[0]==200;assert len(req('memberships')[1])==2
  assert req('switch',target_org='public_safety')[0]==400;assert req('history',org='maintenance')[0]==403
  assert req('switch',target_org='maintenance')[1]['actor']=='r';assert req('history',org='tourism',actor='c')[0]==403;assert req('history',org='maintenance',actor='r')[0]==200
  w=open_demo(p);LocalAuth(w).revoke('alice','maintenance');w.db.close();assert req('history')[0]==401
  assert req('login',username='alice',password=PW)[1]['org']=='tourism';assert len(req('memberships')[1])==1
 finally:proc.terminate();proc.communicate(timeout=10)

def test_expired_mission_pauses(env):
 from responsibility import Responsibility
 a,w,wall,_=env;a.grant('alice','maintenance','c',1005)
 t=w.submit('maintenance','c','2026-11: elemezd a kiadásokat és ellenőrizd a vagyonvédelmi szerződéseket',2)
 worker=Responsibility(w);assert worker.tick(2);before=w.missions.checkpoints('maintenance',t);assert before
 wall[0]=1005;assert not worker.tick(3);assert w.missions.checkpoints('maintenance',t)==before

def test_revoked_secondary_blocks_review(env):
 from work import EXAMPLES
 from work_demo import DEMO_ASSUMPTIONS
 a,w,_,_=env;a.provision('bob','dispatch','c',PW);a.grant('bob','tourism','r')
 # A secondary reviewer cannot approve after revocation, even with a known task ID.
 t=w.submit('tourism','c',EXAMPLES[1],2,assumptions=DEMO_ASSUMPTIONS);assert w.run('tourism','c',t,2)['status']=='awaiting_review'
 a.revoke('bob','tourism')
 with pytest.raises(Rejected):w.approve('tourism','r',t,3)

def test_cross_scope_grants_audit(env):
 a,w,_,_=env;a.grant('alice','maintenance','r',1005);a.revoke('alice','maintenance');events=[json.loads(r[0]) for r in w.db.execute("SELECT body FROM events WHERE org='maintenance' AND request LIKE 'auth:%' ORDER BY seq")];assert [e['kind'] for e in events]==['work_membership_granted','work_membership_revoked'];assert events[0]['expires_utc']==1005 and w.k.verify()
