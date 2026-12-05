import json,pytest
from citizen import Rejected
from local_auth import LocalAuth,AuthDenied
from work_demo import open_demo
from frontline import Frontline
O='security_provider';S='demo-facility';PW='test-only-long-password';PIN='0739'
@pytest.fixture
def env(tmp_path):
 p=tmp_path/'db';w=open_demo(p);clock=[1000];a=LocalAuth(w,wall=lambda:clock[0]);f=Frontline(w,a)
 for actor in ('g1','g2','holder','other'):a.provision('user-'+actor,O,actor,PW)
 f.pins.set(O,'holder',PIN);f.pins.set(O,'other','6285')
 yield w,a,f,clock,p;w.db.close()
def issue(f,req='issue',pin=PIN,actor='g1',revision=0,recipient='holder',t=10):return f.pin_transfer(O,actor,S,req,'key_issue',{'asset':'demo-key','revision':revision,'recipient':recipient},pin,t)
def ret(f,req='return',pin=PIN,revision=1,t=11):return f.pin_transfer(O,'g1',S,req,'key_return',{'asset':'demo-key','revision':revision},pin,t)
def test_round_trip(env):
 w,a,f,_,_=env;b=issue(f);assert b['result']['recipient']=='holder' and b['result']['method']=='recipient_pin';assert w.u.security_ops._asset(O,S,'demo-key')['holder']=='holder';r=ret(f);assert r['result']['recipient']=='holder' and w.u.security_ops._asset(O,S,'demo-key')['holder'] is None;assert w.k.verify();assert 'pin' not in b['result'] and 'pin' not in r['result']
def test_retry_without_pin(env):
 w,a,f,_,_=env;b=issue(f);anchor=w.k.anchor();assert issue(f,pin=None,t=99)==b and w.k.anchor()==anchor;assert w.u.security_ops._asset(O,S,'demo-key')['rev']==1
 with pytest.raises(Rejected,match='collision'):issue(f,revision=1,pin=None)
def test_bad_pin_no_change(env):
 w,a,f,_,_=env;anchor=w.k.anchor()
 with pytest.raises(Rejected,match='invalid or unavailable'):issue(f,pin='6285')
 assert w.k.anchor()==anchor and w.u.security_ops._asset(O,S,'demo-key')['holder'] is None;assert f.db.execute('SELECT count(*) FROM key_pin_failures').fetchone()[0]==1;issue(f)
def test_return_wrong_person(env):
 w,a,f,_,_=env;issue(f)
 with pytest.raises(Rejected):ret(f,pin='6285')
 assert w.u.security_ops._asset(O,S,'demo-key')['holder']=='holder';ret(f)
def test_persistent_rate_limit(env):
 w,a,f,clock,p=env
 for _ in range(5):
  with pytest.raises(Rejected,match='invalid or unavailable'):issue(f,pin='0000')
 w2=open_demo(p)
 try:
  g=Frontline(w2,LocalAuth(w2,wall=lambda:clock[0]));
  with pytest.raises(Rejected,match='temporarily'):issue(g)
  clock[0]+=301;issue(g)
 finally:w2.db.close()
def test_no_login_and_no_plaintext(env):
 w,a,f,_,_=env;r=f.pins._row(O,'holder');assert len(r['salt'])==16 and len(r['verifier'])==32 and PIN.encode()!=r['verifier'];assert f.pins._row(O,'other')['salt']!=r['salt']
 with pytest.raises(AuthDenied):a.login('user-holder',PIN)
 assert len(a.sessions)==0
@pytest.mark.parametrize('bad',['1234','0000','123','１２３４',1234])
def test_invalid_pin_setup(env,bad):
 _,_,f,_,_=env
 with pytest.raises(Rejected):f.pins.set(O,'holder',bad)
def test_disable_reset_revokes_pin(env):
 w,a,f,_,_=env;a.disable('user-holder');assert not f.pins.available(O,'holder')
 with pytest.raises(Rejected):issue(f)
 a.reset('user-holder',PW);assert not f.pins.available(O,'holder')
 with pytest.raises(Rejected):issue(f)
 f.pins.set(O,'holder',PIN);issue(f)
def test_revoke(env):
 _,_,f,_,_=env;f.pins.revoke(O,'holder');assert 'holder' not in f.state(O,'g1',S,10)['pin_recipients']
 with pytest.raises(Rejected):issue(f)
def test_stale_and_off_duty(env):
 _,_,f,_,_=env
 with pytest.raises(Rejected,match='not on duty'):issue(f,actor='g2')
 with pytest.raises(Rejected,match='stale'):issue(f,revision=1)
def test_pending_conflict(env):
 _,_,f,_,_=env;f.record(O,'g1',S,'old','key_issue',{'asset':'demo-key','recipient':'holder'},10)
 with pytest.raises(Rejected,match='pending'):issue(f)
def test_rollback(env,monkeypatch):
 w,a,f,_,_=env;old=w.k._append;anchor=w.k.anchor()
 def fail(o,key,body):
  if key.startswith('frontline:'):raise RuntimeError('simulated receipt failure')
  return old(o,key,body)
 monkeypatch.setattr(w.k,'_append',fail)
 with pytest.raises(RuntimeError):issue(f)
 assert w.k.anchor()==anchor and w.u.security_ops._asset(O,S,'demo-key')['rev']==0;monkeypatch.setattr(w.k,'_append',old);issue(f)
def test_missing_key(env):
 w,a,f,_,_=env;issue(f);f.record(O,'g1',S,'lost','key_missing',{'asset':'demo-key','reference':'incident'},11);ret(f,t=12)
 with pytest.raises(Rejected,match='exception'):issue(f,req='new',revision=2,t=13)

def test_http_pin(tmp_path):
 import subprocess,sys,urllib.request,urllib.error,re
 p=tmp_path/'secure.db';w=open_demo(p);a=LocalAuth(w);f=Frontline(w,a)
 for actor in ('g1','holder'):a.provision('user-'+actor,O,actor,PW)
 f.pins.set(O,'holder',PIN);w.db.close()
 proc=subprocess.Popen([sys.executable,'work_secure.py','--db',str(p),'serve','--port','0'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 try:
  url=proc.stdout.readline().strip().split()[-1];html=urllib.request.urlopen(url,timeout=10).read().decode();token=re.search("const token='([^']+)'",html)[1];assert 'frontline_pin' in html
  def api(action,cookie='',**data):
   req=urllib.request.Request(url+'/api',data=json.dumps({'action':action,**data}).encode(),headers={'Content-Type':'application/json','X-Citizen-Token':token,'Cookie':cookie})
   try:r=urllib.request.urlopen(req,timeout=10)
   except urllib.error.HTTPError as e:r=e
   with r:return r.status,json.load(r),r.headers.get('Set-Cookie','').split(';')[0]
  st,_,cookie=api('login',username='user-g1',password=PW);assert st==200
  assert api('frontline_state',cookie,site=S)[1]['pin_recipients']==['holder']
  x={'site':S,'request':'pin-issue','operation':'key_issue','args':{'asset':'demo-key','revision':0,'recipient':'holder'}}
  assert api('frontline_pin',**x,pin=PIN)[0]==401
  assert api('frontline_pin',cookie,**x,pin='0000')[0]==400
  st,b,extra=api('frontline_pin',cookie,**x,pin=PIN);assert st==200 and not extra and b['result']['confirmed']
  assert api('frontline_pin',cookie,**x)[1]==b
  assert api('session',cookie)[1]['actor']=='g1'
  assert api('frontline_pin',cookie,site=S,request='pin-return',operation='key_return',args={'asset':'demo-key','revision':1},pin=PIN)[0]==200
  assert api('session',cookie)[1]['actor']=='g1'
 finally:proc.terminate();proc.communicate(timeout=10)
 w=open_demo(p);assert w.k.verify() and w.u.security_ops._asset(O,S,'demo-key')['holder'] is None;w.db.close()
