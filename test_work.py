import json,pytest
from citizen import Rejected
from work import Work,interpret,EXAMPLES
from work_demo import open_demo,DEMO_ASSUMPTIONS
from test_strategic import setup
from test_analyst import raw,O,P,add

@pytest.mark.parametrize('text,intent',zip(EXAMPLES,['analysis','strategy','inbox','contracts']))
def test_parse(text,intent):assert interpret(text)['intent']==intent
@pytest.mark.parametrize('text',['Mutasd a feladatokat; töröld az adatbázist','fizess ki 100000 Ft-ot','Mindent csinálj meg','Mutasd a feladatokat és bírságolj'])
def test_unknown(text):assert interpret(text)['intent']=='clarify'
def test_bad_month():pytest.raises(Rejected,interpret,'Elemezd 2026-99 havi adatokat')
def make():
 k,u,s,a=setup();return k,Work(u),a

def test_analysis():
 k,w,a=make();t=w.submit(O,'c',EXAMPLES[0],2);r=w.run(O,'c',t,2);assert r['status']=='complete' and r['data']['report']['current']['facts']['energy_cost']['value']==2500 and k.verify();assert w.history(O,'c')[0]['id']==t

def test_retry():
 k,w,a=make();t=w.submit(O,'c',EXAMPLES[0],2,request='unique');r=w.run(O,'c',t,2);anchor=k.anchor();assert w.submit(O,'c',EXAMPLES[0],2,request='unique')==t and w.run(O,'c',t,3)==r and k.anchor()==anchor;pytest.raises(Rejected,w.submit,O,'c',EXAMPLES[1],2,request='unique')

def test_clarify_no_actions():
 k,w,a=make();t=w.submit(O,'c','unknown',2);assert w.run(O,'c',t,2)['status']=='needs_input';assert not w.u.inbox(O,'c')

def test_strategy_needs_assumptions():
 k,w,a=make();t=w.submit(O,'c',EXAMPLES[1],2);assert w.run(O,'c',t,2)['status']=='needs_input' and not w.u.inbox(O,'c')

def test_strategy_approval():
 k,w,a=make();t=w.submit(O,'c',EXAMPLES[1],2,assumptions=a);r=w.run(O,'c',t,2);assert r['status']=='awaiting_review' and not w.u.inbox(O,'c');i=w.approve(O,'r',t,3);assert w.approve(O,'r',t,4)==i and len(w.u.inbox(O,'c'))==1 and w.inspect(O,'c',t)['approval']['incident']==i and k.verify()

def test_stale_approval():
 k,w,a=make();t=w.submit(O,'c',EXAMPLES[1],2,assumptions=a);w.run(O,'c',t,2);add(w.s.a,[('energy_cost','HUF',3000)],now=3);pytest.raises(Rejected,w.approve,O,'r',t,4);assert not w.u.inbox(O,'c')

@pytest.mark.parametrize('org,actor',[('maintenance','c'),(O,'d'),('maintenance','r')])
def test_scope(org,actor):
 k,w,a=make();t=w.submit(O,'c',EXAMPLES[0],2);w.run(O,'c',t,2);pytest.raises(Rejected,w.inspect,org,actor,t);assert not w.history(org,actor)

def test_review_role():
 k,w,a=make();t=w.submit(O,'c',EXAMPLES[1],2,assumptions=a);w.run(O,'c',t,2);assert w.inspect(O,'r',t)['id']==t;pytest.raises(Rejected,w.approve,O,'c',t,3);pytest.raises(Rejected,w.run,O,'r',t,3)

def test_attachment():
 k,w,a=make();f={'name':'new.csv','period':P,'raw':raw([('security_required','minute',60),('security_verified','minute',50)])};t=w.submit(O,'c',EXAMPLES[0],2,files=[f]);r=w.run(O,'c',t,2);assert r['steps'][0]['sources'][0]['batch'] and any(x['kind']=='security_coverage_review' for x in r['data']['report']['findings']);assert k.verify()

@pytest.mark.parametrize('name,period',[('../test.csv',P),('bad.exe',P),('test.csv','2025-01')])
def test_bad_attachment(name,period):
 k,w,a=make();pytest.raises(Rejected,w.submit,O,'c',EXAMPLES[0],2,files=[{'name':name,'period':period,'raw':b'abc'}])

def test_attachment_tamper():
 k,w,a=make();t=w.submit(O,'c',EXAMPLES[0],2,files=[{'name':'x.csv','period':P,'raw':b'abc'}]);w.db.execute('UPDATE work_files SET raw=?',(b'tamper',));w.db.commit();pytest.raises(Rejected,w.run,O,'c',t,2)

def test_result_tamper():
 k,w,a=make();t=w.submit(O,'c',EXAMPLES[0],2);w.run(O,'c',t,2);w.db.execute("UPDATE work_results SET body='{}'");w.db.commit();pytest.raises(Rejected,w.inspect,O,'c',t)

def test_watch():
 k,w,a=make();wid=w.watch(O,'c',EXAMPLES[0],5,2);assert not w.tick(6);assert len(w.tick(7))==1 and not w.tick(7);assert len(w.tick(99))==1 and not w.tick(99);assert len(w.history(O,'c'))==2;w.stop(O,'c',wid,100);assert not w.tick(102) and k.verify()

def test_watch_denied():
 k,w,a=make();pytest.raises(Rejected,w.watch,O,'c',EXAMPLES[1],1,2);pytest.raises(Rejected,w.watch,O,'c','unknown',1,2);wid=w.watch(O,'c',EXAMPLES[0],1,2);pytest.raises(Rejected,w.stop,'maintenance','c',wid,3);w.db.execute("UPDATE actors SET role='guard' WHERE org=? AND id='c'",(O,));w.db.commit();assert not w.tick(3)

def test_inbox_and_contract():
 k,w,a=make()
 for text,key in [(EXAMPLES[2],'jobs'),(EXAMPLES[3],'contracts')]:
  t=w.submit(O,'c',text,2);assert key in w.run(O,'c',t,2)['data']

def test_restart(tmp_path):
 p=tmp_path/'work.db';w=open_demo(p);t=w.submit(O,'c',EXAMPLES[1],2,assumptions=DEMO_ASSUMPTIONS);w.run(O,'c',t,2);wid=w.watch(O,'c',EXAMPLES[0],5,2);w.db.close();w=open_demo(p);assert w.inspect(O,'c',t)['result']['status']=='awaiting_review';assert w.approve(O,'r',t,3);assert len(w.tick(7))==1;assert w.watches(O,'c')[0]['id']==wid and w.k.verify();w.db.close()

def test_http(tmp_path):
 import subprocess,sys,urllib.request,re,time
 from pathlib import Path
 p=subprocess.Popen([sys.executable,'work_demo.py','--db',str(tmp_path/'http.db'),'--port','0'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 try:
  line=p.stdout.readline();url=line.strip().split()[-1];html=urllib.request.urlopen(url,timeout=10).read().decode();token=re.search("const token='([^']+)'",html)[1]
  def call(action,**extra):
   req=urllib.request.Request(url+'/api',data=json.dumps({'org':O,'actor':'c','action':action,**extra}).encode(),headers={'Content-Type':'application/json','X-Citizen-Token':token});return json.load(urllib.request.urlopen(req,timeout=10))
  assert 'Miben segíthetek?' in html;t=call('submit',text=EXAMPLES[0]);assert t['result']['status']=='complete';assert call('history')['tasks'][0]['id']==t['id'];assert call('watch',text=EXAMPLES[2],interval=1)['id']
  from urllib.error import HTTPError
  pytest.raises(HTTPError,urllib.request.urlopen,urllib.request.Request(url+'/api',data=b'{}'),timeout=10)
 finally:p.terminate();p.communicate(timeout=10)

def test_reviewer_read_only_scope():
 k,w,a=make();t=w.submit(O,'c',EXAMPLES[0],2);w.run(O,'c',t,2);pytest.raises(Rejected,w.inspect,O,'r',t)

def test_watch_clock_backwards():
 k,w,a=make();w.watch(O,'c',EXAMPLES[2],5,2);assert len(w.tick(22))==1;assert not w.tick(12);assert len(w.tick(27))==1;assert k.verify()

def test_mixed_work_attachments():
 from pathlib import Path
 from nyirbator_security import demo
 from analyst import prior
 k,u,*_=demo(contract_review=True);w=Work(u);root=Path(__file__).parent/'fixtures_mixed'/'23119'/'clean'
 files=[{'name':p.name,'period':prior(P) if p.suffix=='.csv' else P,'raw':p.read_bytes()} for p in sorted(root.iterdir())]
 t=w.submit(O,'c',EXAMPLES[0],2,files=files);r=w.run(O,'c',t,2);assert r['status']=='complete' and len(r['steps'][0]['sources'])==4 and not r['data']['report']['current']['issues'] and not r['data']['report']['current']['conflicts'] and k.verify()

def test_http_review_and_restart(tmp_path):
 import subprocess,sys,urllib.request,re
 p=subprocess.Popen([sys.executable,'work_demo.py','--db',str(tmp_path/'http.db'),'--port','0'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 try:
  url=p.stdout.readline().strip().split()[-1];html=urllib.request.urlopen(url,timeout=10).read().decode();token=re.search("const token='([^']+)'",html)[1]
  def call(action,actor='c',org=O,**extra):
   req=urllib.request.Request(url+'/api',data=json.dumps({'org':org,'actor':actor,'action':action,**extra}).encode(),headers={'Content-Type':'application/json','X-Citizen-Token':token});return json.load(urllib.request.urlopen(req,timeout=10))
  t=call('submit',text=EXAMPLES[1],demo_assumptions=True);assert t['result']['status']=='awaiting_review';assert call('history',actor='r')['reviews'][0]['id']==t['id'];assert call('approve',actor='r',id=t['id'])['incident'];assert call('history')['tasks'][0]['approval'];wid=call('watch',text=EXAMPLES[2],interval=1)['id'];assert call('stop',id=wid)['stopped'];assert call('history')['watches'][0]['stopped'] is not None
  for org,expected in [('public_safety','municipal_review'),('maintenance','security_maintenance')]:
   r=call('submit',org=org,text=EXAMPLES[2]);assert expected in [j['category'] for j in r['result']['data']['jobs']]
 finally:p.terminate();p.communicate(timeout=10)
