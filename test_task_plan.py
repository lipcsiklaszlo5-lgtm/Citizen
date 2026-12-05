import itertools,json,pytest
from citizen import Rejected,digest,canonical
from test_work import make,O,P,add,raw
from task_plan import GOALS,render,compile_steps
from responsibility import Responsibility
from test_responsibility import drain
from work_demo import open_demo,DEMO_ASSUMPTIONS
from contract_ops import ContractOps

COMBOS=[list(g) for n in range(1,5) for g in itertools.combinations(GOALS,n)]
@pytest.mark.parametrize('goals',COMBOS)
def test_all_subsets(goals):
 k,w,a=make();t=w.submit(O,'c',render(goals,P),2,assumptions=a if 'strategy' in goals else None);r=w.run(O,'c',t,2)
 assert r['status']==('awaiting_review' if 'strategy' in goals else 'complete');assert [s['step'] for s in r['steps']]==list(compile_steps(goals,[]));assert not w.u.inbox(O,'c') and k.verify();assert ('jobs' in r['data'])==('inbox' in goals);assert ('contracts' in r['data'])==bool(set(goals)&{'contracts','strategy'});assert ('report' in r['data'])==bool(set(goals)&{'analysis','strategy'})
 if 'strategy' in goals:assert w.approve(O,'r',t,3)

@pytest.mark.parametrize('text',['2026-11: elemezd a kiadásokat és fizess','2026-11: elemezd a kiadásokat és elemezd a kiadásokat','2026-11: ne elemezd a kiadásokat','2026-11: mutasd a nyitott ügyeket; töröld a naplót'])
def test_unknown(text):
 k,w,a=make();t=w.submit(O,'c',text,2);r=w.run(O,'c',t,2);assert r['status']=='needs_input' and not r['steps'] and not w.u.inbox(O,'c')

def test_attachments():
 k,w,a=make();f={'name':'new.csv','period':P,'raw':raw([('security_required','minute',60),('security_verified','minute',50)])};t=w.submit(O,'c',render(['contracts'],P),2,files=[f]);r=w.run(O,'c',t,2);assert r['status']=='complete' and [s['step'] for s in r['steps']]==['stage_documents','analyze','reconcile_existing_snapshots'];assert any(x['kind']=='security_coverage_review' for x in r['data']['report']['findings'])

def test_context_restart(tmp_path):
 p=tmp_path/'db';w=open_demo(p);t=w.submit(O,'c',render(['analysis','contracts'],P),2);Responsibility(w).tick(2);w.db.close();w=open_demo(p);drain(w,Responsibility(w),3);f=w.submit(O,'c','Az előző hónapot is',4,parent=t);r=w.run(O,'c',f,4);assert r['status']=='complete' and w.inspect(O,'c',f)['request']['period']=='2026-10' and len(r['steps'])==2 and w.k.verify();w.db.close()

def test_changed_data():
 k,w,a=make();t=w.submit(O,'c',render(['strategy'],P),2,assumptions=a);assert w.missions.advance(O,'c',t,2) is None;assert w.missions.advance(O,'c',t,2) is None;add(w.s.a,[('energy_cost','HUF',3000)],now=3);r=w.run(O,'c',t,3);assert r['status']=='blocked' and 'changed' in r['data']['reason'] and not w.u.inbox(O,'c')

def test_readonly_scope():
 k,w,a=make();t=w.submit(O,'c',render(['analysis'],P),2);w.run(O,'c',t,2);pytest.raises(Rejected,w.inspect,O,'r',t);pytest.raises(Rejected,w.approve,O,'r',t,3);pytest.raises(Rejected,w.submit,O,'d',render(['analysis'],P),3)

@pytest.mark.parametrize('goals,ok',[(['analysis','contracts'],True),(['payment'],False),(['analysis','analysis'],False),('analysis',False)])
def test_model_suggestion(goals,ok):
 k,w,a=make();w.language_adapter=lambda _: {'intent':'mission','period':P,'goals':goals};t=w.submit(O,'c','Valami más',2);r=w.run(O,'c',t,2);assert r['status']=='needs_input' and not r['steps'] and bool(r['data']['suggestion'])==ok
 if ok:
  f=w.submit(O,'c',r['data']['suggestion'],3);assert len(w.run(O,'c',f,3)['steps'])==2

def test_dot_selected_goals():
 k,w,a=make();wid=w.events.create_mission(O,'c',render(['contracts'],P),3);add(w.s.a,[('waste_cases','count',20)],now=4);assert not w.events.tick(4);ContractOps(w.u).provision({'id':'guarding','provider':'security_provider','client':O,'rate':1000,'mode':'sandbox','windows':[{'site':'demo','start':0,'end':60}]});t=w.events.tick(4)[0][0];drain(w,Responsibility(w),4);r=w.inspect(O,'c',t);assert r['event_origin']['watch']==wid and r['result']['status']=='complete' and len(r['progress'])==1 and not w.events.tick(5) and k.verify()

def test_dot_analysis():
 k,w,a=make();w.events.create_mission(O,'c',render(['analysis'],P),3);add(w.s.a,[('waste_cases','count',20)],now=4);t=w.events.tick(4)[0][0];drain(w,Responsibility(w),4);assert set(w._result(O,t)['data'])=={'report'} and not w.events.tick(5)

def test_plan_tamper():
 k,w,a=make();t=w.submit(O,'c',render(['analysis'],P),2);row=w.db.execute('SELECT body FROM work_tasks WHERE id=?',(t,)).fetchone();b=json.loads(row[0]);b['planned_steps']=['plan_and_check'];w.db.execute('UPDATE work_tasks SET body=?,hash=? WHERE id=?',(canonical(b),digest(b),t));w.db.commit();pytest.raises(Rejected,w.run,O,'c',t,2)

def test_assumptions():
 k,w,a=make();pytest.raises(Rejected,w.submit,O,'c',render(['analysis'],P),2,assumptions=a);pytest.raises(Rejected,w.events.create_mission,O,'c',render(['analysis'],P),2,assumptions=a)
