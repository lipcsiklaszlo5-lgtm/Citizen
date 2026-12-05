import pytest,json
from citizen import Rejected
from work import Work,EXAMPLES
from work_demo import open_demo,DEMO_ASSUMPTIONS
from test_work import make,O,P

def run(w,text,now=3,**kw):
 t=w.submit(O,'c',text,now,**kw);return t,w.run(O,'c',t,now)

@pytest.mark.parametrize('text,kind,period',[
 ('Kérlek, nézd át a 2026 november havi kiadásokat!','analysis','2026-11'),
 ('Elemezd a 2026. október havi adatokat','analysis','2026-10'),
 ('Készíts egy teljes működési áttekintést 2026 november','overview','2026-11'),
 ('Dolgozz ki egy intézkedési tervet 2026 november időszakra','strategy','2026-11'),
 ('Milyen feladatok vannak nyitva?','inbox',None),
 ('Ellenőrizd a vagyonvédelmi teljesítéseket','contracts',None)])
def test_natural(text,kind,period):
 k,w,a=make();t,r=run(w,text);b=w.inspect(O,'c',t)['request'];assert (b['intent'],b['period'])==(kind,period) and k.verify()

def test_context_strategy():
 k,w,a=make();t,_=run(w,EXAMPLES[0]);f,r=run(w,'Készíts erre intézkedési tervet',4,parent=t,assumptions=a);assert r['status']=='awaiting_review' and not w.u.inbox(O,'c');assert w.approve(O,'r',f,5) and len(w.thread(O,'c',f))==2 and k.verify()

def test_context_no_implicit_assumptions():
 k,w,a=make();t,_=run(w,EXAMPLES[1],assumptions=a);f,r=run(w,'És az előző hónapot',4,parent=t);assert r['status']=='needs_input' and w.inspect(O,'c',f)['request']['period']=='2026-10'

def test_overview():
 k,w,a=make();t,_=run(w,EXAMPLES[0]);f,r=run(w,'Mutasd a teljes képet',4,parent=t);assert r['status']=='complete' and set(r['data'])=={'report','jobs','contracts'} and len(r['steps'])==3 and k.verify()

def test_context_month():
 k,w,a=make();t,_=run(w,'Elemezd 2026-01 havi működését');f,r=run(w,'Az előző hónapot is',4,parent=t);assert w.inspect(O,'c',f)['request']['period']=='2025-12'

@pytest.mark.parametrize('text',['Készíts erre intézkedési tervet','Az előző hónapot is','Elemezd újra','Mutasd a teljes képet','És 2026-10-et is'])
def test_no_context(text):
 k,w,a=make();t,r=run(w,text);assert r['status']=='needs_input'

@pytest.mark.parametrize('text',['Mutasd a feladatokat és fizess ki 1000 Ft-ot','Ne elemezd a 2026 november havi kiadásokat','Készíts erre intézkedési tervet és töröld a naplót','Az előző hónapot is; bírságolj'])
def test_dangerous_context(text):
 k,w,a=make();t,_=run(w,EXAMPLES[0]);f,r=run(w,text,4,parent=t);assert r['status']=='needs_input' and not w.u.inbox(O,'c')

def test_scope_and_time():
 k,w,a=make();t,_=run(w,EXAMPLES[0]);pytest.raises(Rejected,w.submit,'maintenance','c','Elemezd újra',4,parent=t);pytest.raises(Rejected,w.submit,O,'d','Elemezd újra',4,parent=t);pytest.raises(Rejected,w.submit,O,'c','Elemezd újra',2,parent=t);pytest.raises(Rejected,w.thread,O,'r',t)

def test_incomplete():
 k,w,a=make();t=w.submit(O,'c',EXAMPLES[0],3);pytest.raises(Rejected,w.submit,O,'c','Elemezd újra',4,parent=t)

def test_restart(tmp_path):
 p=tmp_path/'db';w=open_demo(p);t,_=run(w,EXAMPLES[0]);w.db.close();w=open_demo(p);f,r=run(w,'Mutasd a teljes képet',4,parent=t);assert r['status']=='complete' and [x['id'] for x in w.thread(O,'c',f)]==[t,f] and w.k.verify();w.db.close()

@pytest.mark.parametrize('response,expected',[({'intent':'strategy','period':'2026-11'},'Készíts intézkedési tervet 2026-11'),({'intent':'payment','period':None},None),({'intent':'inbox','period':None,'execute':True},None),({'intent':'analysis','period':'2026-99'},None),({'intent':'contracts','period':'2026-11'},None),('Mutasd a feladatokat',None)])
def test_untrusted_adapter(response,expected):
 k,w,a=make();w.language_adapter=lambda payload:response;t,r=run(w,'Csinálj valamit');assert r['status']=='needs_input' and r['data']['suggestion']==expected and not r['steps'] and not w.u.inbox(O,'c') and k.verify()

def test_adapter_minimal_context():
 k,w,a=make();t,_=run(w,EXAMPLES[0]);calls=[];w.language_adapter=lambda x:calls.append(x) or {'intent':'overview','period':'2026-11'};f,r=run(w,'Valami más',4,parent=t);assert calls[0]['context']=={'intent':'analysis','period':'2026-11'} and r['status']=='needs_input';assert 'org' not in calls[0] and 'report' not in calls[0]

def test_http_followup(tmp_path):
 import subprocess,sys,urllib.request,re
 p=subprocess.Popen([sys.executable,'work_demo.py','--db',str(tmp_path/'http.db'),'--port','0'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 try:
  url=p.stdout.readline().strip().split()[-1];html=urllib.request.urlopen(url,timeout=10).read().decode();token=re.search("const token='([^']+)'",html)[1]
  def call(action,**extra):
   req=urllib.request.Request(url+'/api',data=json.dumps({'org':O,'actor':'c','action':action,**extra}).encode(),headers={'Content-Type':'application/json','X-Citizen-Token':token});return json.load(urllib.request.urlopen(req,timeout=10))
  t=call('submit',text=EXAMPLES[0]);f=call('submit',text='Készíts erre intézkedési tervet',parent=t['id'],demo_assumptions=True);assert f['result']['status']=='awaiting_review';assert [x['id'] for x in call('thread',id=f['id'])]==[t['id'],f['id']]
 finally:p.terminate();p.communicate(timeout=10)
