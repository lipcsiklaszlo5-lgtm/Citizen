import pytest,json
from citizen import Rejected
from work_demo import open_demo
from local_auth import LocalAuth
from frontline import Frontline
O='security_provider'; S='demo-facility'; PW='synthetic-long-password'
@pytest.fixture
def env(tmp_path):
 p=tmp_path/'db';w=open_demo(p);a=LocalAuth(w)
 for actor in ('g1','g2','holder','other','c','r'):a.provision('user-'+actor,O,actor,PW)
 f=Frontline(w,a);yield w,a,f,p;w.db.close()
def do(f,a,req,op,x,t=10):return f.record(O,a,S,req,op,x,t)
def arrive(f,req='in',t=10):return do(f,'g1',req,'arrive',{'visit':'v1','reference':'ref1','due':20},t)
def issue(f):return do(f,'g1','issue','key_issue',{'asset':'demo-key','recipient':'holder'})['result']['proposal']
def test_retry_across_minutes(env):
 w,a,f,p=env;b=arrive(f);anchor=w.k.anchor();assert arrive(f,t=19)==b and w.k.anchor()==anchor
 with pytest.raises(Rejected,match='collision'):do(f,'g1','in','arrive',{'visit':'v2','reference':'ref1','due':20},19)
 assert len(f.state(O,'g1',S,20)['report']['open_visits'])==1
@pytest.mark.parametrize('actor,op,args',[('g2','arrive',{'visit':'v','reference':'ref','due':20}),('holder','arrive',{'visit':'v','reference':'ref','due':20}),('c','key_resolve',{'asset':'demo-key','reference':'ref'}),('g1','arrive',{'visit':'v','reference':'ref','due':True}),('g1','arrive',{'visit':'v','reference':'ref','due':20,'actor':'g2'})])
def test_invalid(env,actor,op,args):
 w,a,f,p=env;anchor=w.k.anchor()
 with pytest.raises(Rejected):do(f,actor,'bad',op,args)
 assert anchor==w.k.anchor()
def test_site(env):
 w,a,f,p=env
 with pytest.raises(Rejected):f.state(O,'g1','foreign',10)
def test_recipient_minimum_and_confirmation(env):
 w,a,f,p=env;arrive(f);pid=issue(f);state=f.state(O,'holder',S,11);assert 'report' not in state and 'recipients' not in state and state['proposals'][0]['id']==pid;assert not f.state(O,'other',S,11)['proposals']
 with pytest.raises(Rejected):do(f,'other','wrong','key_confirm',{'proposal':pid},11)
 b=do(f,'holder','confirm','key_confirm',{'proposal':pid},11);assert w.u.security_ops._asset(O,S,'demo-key')['rev']==1;anchor=w.k.anchor();assert do(f,'holder','confirm','key_confirm',{'proposal':pid},40)==b and w.k.anchor()==anchor
 assert w.k.verify()
def test_pending_duplicate(env):
 w,a,f,p=env;issue(f)
 with pytest.raises(Rejected,match='already pending'):do(f,'g1','second','key_issue',{'asset':'demo-key','recipient':'holder'},11)
def test_expired_confirmation(env):
 w,a,f,p=env;pid=issue(f)
 with pytest.raises(Rejected):do(f,'holder','confirm','key_confirm',{'proposal':pid},41)
 assert w.u.security_ops._asset(O,S,'demo-key')['holder'] is None

def test_disabled_counterpart(env):
 w,a,f,p=env;pid=issue(f);a.disable('user-g1');assert not f.state(O,'holder',S,11)['proposals']
 with pytest.raises(Rejected):do(f,'holder','confirm','key_confirm',{'proposal':pid},11)
def test_handover_retry_after_shift(env):
 w,a,f,p=env;arrive(f);pid=do(f,'g1','shift','handover_propose',{'incoming':'g2'},11)['result']['proposal'];assert f.state(O,'g2',S,12)['handovers'][0]['id']==pid;do(f,'g2','take','handover_confirm',{'proposal':pid},12);assert not f.state(O,'g1',S,12)['on_duty'];assert arrive(f,t=13)['recorded_at']==10;do(f,'g2','out','depart',{'visit':'v1'},13);assert not f.state(O,'g2',S,13)['report']['open_visits']
def test_rollback_receipt_failure(env,monkeypatch):
 w,a,f,p=env;old=w.k._append;anchor=w.k.anchor()
 def fail(o,key,body):
  if key.startswith('frontline:'):raise RuntimeError('simulated write failure')
  return old(o,key,body)
 monkeypatch.setattr(w.k,'_append',fail)
 with pytest.raises(RuntimeError):arrive(f)
 assert w.k.anchor()==anchor and not f.state(O,'g1',S,10)['report']['open_visits'];monkeypatch.setattr(w.k,'_append',old);arrive(f);assert w.k.verify()
@pytest.mark.parametrize('sql',["DELETE FROM frontline_receipts","UPDATE frontline_receipts SET body='{}'"])
def test_receipt_tampering(env,sql):
 w,a,f,p=env;arrive(f);w.db.execute(sql);w.db.commit()
 with pytest.raises(Rejected):arrive(f,t=11)
def test_restart(env):
 w,a,f,p=env;b=arrive(f);w2=open_demo(p)
 try:assert arrive(Frontline(w2,LocalAuth(w2)),t=30)==b and w2.k.verify()
 finally:w2.db.close()
def test_guard_cannot_use_management_work(env):
 w,a,f,p=env;w.principal_guard=a.authorize_principal
 with pytest.raises(Rejected):w.submit(O,'g1','Mutasd a feladatokat',10)
def test_deadlines_missing_and_return(env):
 w,a,f,p=env;pid=issue(f);do(f,'holder','confirm','key_confirm',{'proposal':pid},11);do(f,'g1','due','key_due',{'asset':'demo-key','revision':1,'due':15},12);do(f,'g1','lost','key_missing',{'asset':'demo-key','reference':'incident'},16);assert f.state(O,'c',S,16)['report']['keys'][0]['overdue'];ret=do(f,'g1','ret','key_return',{'asset':'demo-key','recipient':'holder'},17)['result']['proposal'];do(f,'holder','retconfirm','key_confirm',{'proposal':ret},18);do(f,'r','resolve','key_resolve',{'asset':'demo-key','reference':'found'},19);assert not f.state(O,'c',S,19)['report']['keys'][0]['missing_reported'];do(f,'c','deadline','shift_due',{'revision':0,'due':20},19);assert f.state(O,'c',S,21)['report']['handover_overdue']

def test_http_frontline(tmp_path):
 import subprocess,sys,urllib.request,urllib.error,re,time
 p=tmp_path/'secure.db';w=open_demo(p);a=LocalAuth(w)
 for actor in ('g1','g2','holder','other','c','r'):a.provision('user-'+actor,O,actor,PW)
 w.db.close();proc=subprocess.Popen([sys.executable,'work_secure.py','--db',str(p),'serve','--port','0'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 try:
  url=proc.stdout.readline().strip().split()[-1];html=urllib.request.urlopen(url,timeout=10).read().decode();token=re.search("const token='([^']+)'",html)[1];assert 'frontline_record' in html
  def api(action,cookie='',**data):
   req=urllib.request.Request(url+'/api',data=json.dumps({'action':action,**data}).encode(),headers={'Content-Type':'application/json','X-Citizen-Token':token,'Cookie':cookie})
   try:r=urllib.request.urlopen(req,timeout=10)
   except urllib.error.HTTPError as e:r=e
   with r:return r.status,json.load(r),r.headers.get('Set-Cookie','').split(';')[0]
  def login(actor):
   status,result,cookie=api('login',username='user-'+actor,password=PW);assert status==200 and result['actor']==actor;return cookie
  def record(cookie,request,operation,args,**extra):return api('frontline_record',cookie,site=S,request=request,operation=operation,args=args,**extra)
  assert api('frontline_sites')[0]==401
  g1=login('g1');g2=login('g2');holder=login('holder');other=login('other');c=login('c');r=login('r')
  assert api('frontline_sites',g1)[1]==[S];assert api('frontline_state',g2,site=S)[1]['on_duty'] is False
  due=int(time.time()//60)+60;x={'visit':'v1','reference':'ref','due':due};assert record(g1,'in','arrive',x,actor='g2')[0]==403
  assert record(g2,'in','arrive',x)[0]==400;status,b,_=record(g1,'in','arrive',x);assert status==200 and record(g1,'in','arrive',x)[1]==b
  status,b,_=record(g1,'issue','key_issue',{'asset':'demo-key','recipient':'holder'});assert status==200;pid=b['result']['proposal']
  assert 'report' not in api('frontline_state',holder,site=S)[1];assert record(other,'wrong','key_confirm',{'proposal':pid})[0]==400
  assert record(holder,'confirm','key_confirm',{'proposal':pid})[0]==200;assert record(holder,'confirm','key_confirm',{'proposal':pid})[0]==200
  assert record(g1,'lost','key_missing',{'asset':'demo-key','reference':'incident'})[0]==200
  assert record(r,'resolve','key_resolve',{'asset':'demo-key','reference':'found'})[0]==400
  assert record(g1,'handover','handover_propose',{'incoming':'g2'})[0]==200;pending=api('frontline_state',g2,site=S)[1]['handovers'][0]['id'];assert record(g2,'handover-confirm','handover_confirm',{'proposal':pending})[0]==200
  assert record(g1,'out','depart',{'visit':'v1'})[0]==400;assert record(g2,'out','depart',{'visit':'v1'})[0]==200
  st,b,_=api('submit',c,text='Ellenőrizd a portaszolgálatot',request='frontline-report');assert st==200 and not b['result']['data']['reception']['open_visits']
  assert api('history',g1)[0]==400;api('logout',holder);assert api('frontline_state',holder,site=S)[0]==401
 finally:proc.terminate();proc.communicate(timeout=10)
 w=open_demo(p);assert w.k.verify();w.db.close()
