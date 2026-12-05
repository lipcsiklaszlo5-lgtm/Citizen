import json,re,subprocess,sys,urllib.request,urllib.error,sqlite3
import pytest
from local_auth import LocalAuth,AuthDenied,AuthThrottled
from work_demo import open_demo,build_server
from citizen import Rejected

PW='test-only-long-password'
@pytest.fixture
def auth(tmp_path):
 w=open_demo(tmp_path/'auth.db');clock=[0];a=LocalAuth(w,lambda:clock[0]);a.provision('alice','tourism','c',PW)
 yield a,clock
 w.db.close()

def test_storage_and_scope(auth):
 a,_=auth;r=a._account('alice');assert PW.encode() not in r['verifier'] and len(r['salt'])==16 and len(r['verifier'])==32
 t,i=a.login('alice',PW);assert i=={'username':'alice','org':'tourism','actor':'c','role':'coordinator'};assert a.resolve(t)==i and t not in a.sessions and a.w.k.verify()

def test_independent_salts(auth):
 a,_=auth;a.provision('bob','tourism','r',PW);x,y=a._account('alice'),a._account('bob');assert x['salt']!=y['salt'] and x['verifier']!=y['verifier']

@pytest.mark.parametrize('name,org,actor,pw',[('alice','tourism','r',PW),('other','tourism','c',PW),('bad name','tourism','r',PW),('other','tourism','r','short'),('other','tourism','missing',PW)])
def test_bad_provision(auth,name,org,actor,pw):
 a,_=auth
 with pytest.raises(Rejected):a.provision(name,org,actor,pw)

def test_logout(auth):
 a,_=auth;t,_=a.login('alice',PW);a.logout(t);a.logout(t)
 with pytest.raises(AuthDenied):a.resolve(t)

def test_disable_reset_revokes_all(auth):
 a,_=auth;t,_=a.login('alice',PW);t2,_=a.login('alice',PW);a.disable('alice')
 for token in (t,t2):
  with pytest.raises(AuthDenied):a.resolve(token)
 with pytest.raises(AuthDenied):a.login('alice',PW)
 a.reset('alice','new-test-password');new,_=a.login('alice','new-test-password');assert a.resolve(new)['actor']=='c'
 with pytest.raises(AuthDenied):a.login('alice',PW)
 assert a.w.k.verify()

def test_role_change_revokes(auth):
 a,_=auth;t,_=a.login('alice',PW);a.db.execute("UPDATE actors SET role='reviewer' WHERE org='tourism' AND id='c'");a.db.commit()
 with pytest.raises(AuthDenied):a.resolve(t)
 with pytest.raises(AuthDenied):a.login('alice',PW)

def test_idle_poll_not_activity(auth):
 a,c=auth;t,_=a.login('alice',PW);c[0]=1799;assert a.resolve(t,touch=False);c[0]=1800
 with pytest.raises(AuthDenied):a.resolve(t,touch=False)

def test_absolute_expiry(auth):
 a,c=auth;t,_=a.login('alice',PW)
 for n in range(1000,28800,1000):c[0]=n;assert a.resolve(t)
 c[0]=28800
 with pytest.raises(AuthDenied):a.resolve(t)

def test_rate_limit(auth):
 a,c=auth
 for _ in range(5):
  with pytest.raises(AuthDenied,match='invalid credentials'):a.login('unknown',PW)
 with pytest.raises(AuthThrottled):a.login('alice',PW)
 c[0]=60;assert a.login('alice',PW)

def test_restart_invalidates_session(auth):
 a,_=auth;t,_=a.login('alice',PW);new=LocalAuth(a.w)
 with pytest.raises(AuthDenied):new.resolve(t)
 assert new.login('alice',PW)

def test_demo_cannot_open_authenticated_database(tmp_path):
 p=tmp_path/'secure.db';w=open_demo(p);LocalAuth(w);w.db.close()
 with pytest.raises(Rejected,match='authenticated database'):build_server(p,0)

def test_http_session_boundary(tmp_path):
 p=tmp_path/'secure.db';w=open_demo(p);a=LocalAuth(w);a.provision('alice','tourism','c',PW);a.provision('bob','tourism','r',PW);a.provision('other','maintenance','c',PW);a.provision('director','tourism','d',PW);w.db.close()
 proc=subprocess.Popen([sys.executable,'work_secure.py','--db',str(p),'serve','--port','0'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 try:
  url=proc.stdout.readline().strip().split()[-1];html=urllib.request.urlopen(url,timeout=10).read().decode();token=re.search("const token='([^']+)'",html)[1];assert 'secure=true' in html
  def req(action,cookie=None,headers=None,**data):
   h={'Content-Type':'application/json','X-Citizen-Token':token};h.update(headers or {});
   if cookie:h['Cookie']=cookie
   q=urllib.request.Request(url+'/api',data=json.dumps({'action':action,**data}).encode(),headers=h)
   try:r=urllib.request.urlopen(q,timeout=10)
   except urllib.error.HTTPError as e:r=e
   with r:return r.status,json.load(r),r.headers.get('Set-Cookie','')
  assert req('history',org='tourism',actor='c')[0]==401
  assert req('login',username='alice',password=PW,headers={'Origin':'https://evil.invalid'})[0]==403
  assert req('login',username='alice',password=PW,headers={'X-Citizen-Token':'wrong'})[0]==403
  st,i,header=req('login',username='alice',password=PW);assert st==200 and i['actor']=='c' and 'HttpOnly' in header and 'SameSite=Strict' in header;cookie=header.split(';')[0]
  assert req('session',cookie)[1]==i
  assert req('history',cookie,actor='r')[0]==403
  assert req('history',cookie,org='maintenance')[0]==403
  st,t,_=req('submit',cookie,text='Mutasd a feladatokat');assert st==200 and t['owner']=='c'
  assert req('approve',cookie,id=t['id'])[0]==400
  from work import EXAMPLES
  st,plan,_=req('submit',cookie,text=EXAMPLES[1],demo_assumptions=True);assert st==200 and plan['result']['status']=='awaiting_review'
  assert req('approve',cookie,id=plan['id'])[0]==400
  assert t['id'] in [item['id'] for item in req('history',cookie)[1]['tasks']]
  st,_,h2=req('login',username='other',password=PW);assert st==200;other=h2.split(';')[0];assert req('thread',other,id=t['id'])[0]==400
  assert req('logout',cookie)[0]==200 and req('history',cookie)[0]==401
  st,_,h3=req('login',username='bob',password=PW);assert st==200;bob=h3.split(';')[0]
  assert req('history',bob)[1]['reviews'][0]['id']==plan['id']
  assert req('approve',bob,id=plan['id'])[1]['incident']
  st,_,h4=req('login',username='director',password=PW);assert st==200;director=h4.split(';')[0]
  assert req('submit',director,text='Mutasd a városi kapacitásokat')[0]==400
  with sqlite3.connect(p) as db:db.execute("UPDATE actors SET role='guard' WHERE org='tourism' AND id='r'")
  assert req('history',bob)[0]==401
 finally:proc.terminate();proc.communicate(timeout=10)


def test_disabled_account_pauses_existing_responsibility(auth):
 from work import EXAMPLES
 from responsibility import Responsibility
 from work_demo import DEMO_ASSUMPTIONS
 a,_=auth;w=a.w;w.principal_guard=a.authorize_principal
 watch=w.watch('tourism','c',EXAMPLES[0],1,2)
 mission=w.submit('tourism','c','Készíts teljes működési jelentést és intézkedési tervet 2026-11',2,assumptions=DEMO_ASSUMPTIONS)
 a.disable('alice');assert not w.tick(3);assert not Responsibility(w).tick(3);assert not w.missions.checkpoints('tourism',mission)
 a.reset('alice','new-test-password');assert w.tick(4);assert Responsibility(w).tick(4)

def test_disable_prevents_approval_of_old_plan(auth):
 from work import EXAMPLES
 from work_demo import DEMO_ASSUMPTIONS
 a,_=auth;w=a.w;a.provision('bob','tourism','r',PW);w.principal_guard=a.authorize_principal
 t=w.submit('tourism','c',EXAMPLES[1],2,assumptions=DEMO_ASSUMPTIONS);assert w.run('tourism','c',t,2)['status']=='awaiting_review';a.disable('alice')
 with pytest.raises(Rejected,match='account unavailable'):w.approve('tourism','r',t,3)
