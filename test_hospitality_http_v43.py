"""Local HTTP identity and work result integration."""
import json,re,subprocess,sys,urllib.request,urllib.error
from local_auth import LocalAuth
from work_demo import open_demo

def test_mixed_hospitality_http(tmp_path):
 p=tmp_path/'db';w=open_demo(p);w.k.actor('tourism','c2','coordinator');a=LocalAuth(w);pw='test-only-long-password';a.provision('cashier','tourism','c',pw);a.provision('second','tourism','c2',pw);a.provision('reviewer','tourism','r',pw);a.provision('other','maintenance','c',pw);w.db.close()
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
  c=login('cashier');c2=login('second');r=login('reviewer');other=login('other')
  assert req('hospitality_state',other,site='bath')[0]==400
  assert record(r,'open',{'id':'s','opening':1000},'open')[0]==400
  assert record(c,'open',{'id':'s','opening':1000},'open')[0]==200
  z=record(c2,'open',{'id':'s2','opening':2000,'register':'second'},'open2');assert z[0]==200,z
  args={'id':'ticket1','category':'adult','quantity':1,'payment':[{'shift':'s','method':'cash','ref':'receipt1','amount':1000},{'shift':'s','method':'card','ref':'receipt2','amount':2000}]}
  assert record(c2,'ticket',args,'wrong')[0]==400
  st,t,_=record(c,'ticket',args,'ticket');assert st==200 and record(c,'ticket',args,'ticket')[1]==t
  assert record(c,'admit',{'id':'ticket1','quantity':1},'admit')[0]==200
  st,z,_=record(c,'close',{'id':'s','counted':1990,'card_total':2000},'close');assert st==200 and z['cash_delta']==-10
  assert record(c,'review_close',{'id':'s','reason':'review'},'review')[0]==400
  assert record(r,'review_close',{'id':'s','reason':'review'},'review')[0]==200
  st,t,_=req('submit',c,text='Ellenőrizd a strand pénztárát!');assert st==200 and t['result']['data']['hospitality']['recorded_inside_count']==1
  assert t['result']['data']['hospitality']['daily']['net_payments_huf']==3000
  assert record(c2,'close',{'id':'s2','counted':2000,'card_total':0},'close2')[0]==200
  assert req('hospitality_state',c,site='camp')[1]['transactions']==[]
  assert req('logout',c)[0]==200 and req('hospitality_state',c,site='bath')[0]==401
 finally:
  proc.terminate();proc.communicate(timeout=10)
