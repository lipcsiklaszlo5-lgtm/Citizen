"""Local HTTP identity and work result integration."""
import json,re,subprocess,sys,urllib.request,urllib.error
from local_auth import LocalAuth
from work_demo import open_demo

def test_hospitality_http(tmp_path):
 p=tmp_path/'db';w=open_demo(p);a=LocalAuth(w);pw='test-only-long-password';a.provision('cashier','tourism','c',pw);a.provision('reviewer','tourism','r',pw);a.provision('other','maintenance','c',pw);w.db.close()
 proc=subprocess.Popen([sys.executable,'work_secure.py','--db',str(p),'serve','--port','0','--experimental-hospitality'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 try:
  url=proc.stdout.readline().strip().split()[-1];html=urllib.request.urlopen(url,timeout=10).read().decode();token=re.search("const token='([^']+)'",html)[1]
  def req(action,cookie=None,**data):
   h={'Content-Type':'application/json','X-Citizen-Token':token};
   if cookie:h['Cookie']=cookie
   q=urllib.request.Request(url+'/api',data=json.dumps({'action':action,**data}).encode(),headers=h)
   try:r=urllib.request.urlopen(q,timeout=10)
   except urllib.error.HTTPError as e:r=e
   with r:return r.status,json.load(r),r.headers.get('Set-Cookie','').split(';')[0]
  def login(name):
   st,_,cookie=req('login',username=name,password=pw);assert st==200;return cookie
  def record(cookie,operation,args,request):return req('hospitality_record',cookie,site='bath',operation=operation,args=args,request=request)
  assert req('hospitality_state',site='bath')[0]==401
  c=login('cashier');r=login('reviewer');other=login('other')
  assert req('hospitality_state',other,site='bath')[0]==400
  assert record(r,'open',{'id':'s','opening':1000},'open')[0]==400
  assert record(c,'open',{'id':'s','opening':1000},'open')[0]==200
  args={'id':'ticket1','category':'adult','quantity':1,'payment':{'shift':'s','method':'cash','ref':'receipt1','amount':3000}}
  st,t,_=record(c,'ticket',args,'ticket');assert st==200 and record(c,'ticket',args,'ticket')[1]==t
  assert record(c,'admit',{'id':'ticket1','quantity':1},'admit')[0]==200
  st,z,_=record(c,'close',{'id':'s','counted':3990,'card_total':0},'close');assert st==200 and z['cash_delta']==-10
  assert record(c,'review_close',{'id':'s','reason':'review'},'review')[0]==400
  assert record(r,'review_close',{'id':'s','reason':'review'},'review')[0]==200
  st,t,_=req('submit',c,text='Ellenőrizd a strand pénztárát!');assert st==200 and t['result']['data']['hospitality']['recorded_inside_count']==1
  assert req('hospitality_state',c,site='camp')[1]['transactions']==[]
  assert req('logout',c)[0]==200 and req('hospitality_state',c,site='bath')[0]==401
 finally:
  proc.terminate();proc.communicate(timeout=10)
