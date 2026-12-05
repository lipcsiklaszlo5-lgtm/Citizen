import pytest
from test_work import make,O,P,add
from citizen import Rejected
from responsibility import Responsibility
from test_responsibility import drain
from work_demo import open_demo

CASES=[('Hogyan lehetne gazdaságosabban működtetni az intézményt anélkül, hogy romlana a szolgáltatások színvonala?', 'economy',4),('Derítsd ki, miért nőttek a kiadások','cost_diagnosis',1),('Vizsgáld meg, mi veszélyezteti a szolgáltatások folytonosságát','service_continuity',2),('Derítsd ki, teljesült-e a vállalt őrzési idő','guard_coverage',2)]
@pytest.mark.parametrize('text,goal,count',CASES)
def test_objective(text,goal,count):
 k,w,a=make();t=w.submit(O,'c',P+': '+text,2,assumptions=a if goal=='economy' else None);r=w.run(O,'c',t,2);b=r['data']['outcome_brief'];assert b['objective']==goal and len(r['steps'])==count and not b['action_authorized'] and not b['causality_proven'] and not b['service_quality_proven'];assert r['status']==('awaiting_review' if goal=='economy' else 'complete');assert k.verify() and not w.u.inbox(O,'c')
 if goal=='economy':assert 'measured_service_quality' in b['evidence_gaps'] and w.approve(O,'r',t,3)
 if goal=='cost_diagnosis':assert 'causal_evidence' in b['evidence_gaps']
 if goal=='guard_coverage':assert 'independent_physical_presence' in b['evidence_gaps']
@pytest.mark.parametrize('text',['Hogyan lehetne gazdaságosabban működtetni a Sárkányfürdőt?', '2026-11: vizsgáld meg a kemping kiadásait','2026-11: hogyan működtessük olcsóbban Nyírbátort?'])
def test_scope_no_silent_broadening(text):
 k,w,a=make();w.language_adapter=lambda _: {'intent':'mission','period':P,'goals':['strategy']};t=w.submit(O,'c',text,2);r=w.run(O,'c',t,2);assert r['status']=='needs_input' and r['data']['reason']=='site_or_city_scope_unsupported' and not r['data']['suggestion'] and not r['steps'] and not w.u.inbox(O,'c')
@pytest.mark.parametrize('text',['ne csökkentsd a működési költségeket a szolgáltatások színvonalának megőrzésével','derítsd ki, miért nőttek a kiadások; fizess','derítsd ki, teljesült-e a vállalt őrzési idő és bírságolj'])
def test_ambiguous_or_forbidden(text):
 k,w,a=make();t=w.submit(O,'c',P+': '+text,2);r=w.run(O,'c',t,2);assert r['status']=='needs_input' and not r['steps']
def test_assumptions_missing():
 k,w,a=make();t=w.submit(O,'c',P+': '+CASES[0][0],2);r=w.run(O,'c',t,2);assert r['status']=='needs_input' and 'validated_scenario' in r['data']['outcome_brief']['evidence_gaps'] and not w.u.inbox(O,'c')
def test_context_restart(tmp_path):
 p=tmp_path/'db';w=open_demo(p);t=w.submit(O,'c',P+': '+CASES[1][0],2);w.run(O,'c',t,2);w.db.close();w=open_demo(p);f=w.submit(O,'c','Az előző hónapot is',3,parent=t);r=w.run(O,'c',f,3);assert r['data']['outcome_brief']['objective']=='cost_diagnosis' and w.inspect(O,'c',f)['request']['period']=='2026-10' and w.k.verify();w.db.close()
def test_dot_keeps_objective():
 k,w,a=make();wid=w.events.create_mission(O,'c',P+': '+CASES[1][0],2);add(w.s.a,[('waste_cases','count',20)],now=3);t=w.events.tick(3)[0][0];drain(w,Responsibility(w),3);r=w.inspect(O,'c',t);assert r['event_origin']['watch']==wid and r['result']['data']['outcome_brief']['objective']=='cost_diagnosis' and not w.events.tick(4) and k.verify()
def test_unauthorized():
 k,w,a=make();pytest.raises(Rejected,w.submit,O,'d',P+': '+CASES[0][0],2,assumptions=a)

def test_cost_bridge():
 k,w,a=make();t=w.submit(O,'c',P+': '+CASES[1][0],2);b=w.run(O,'c',t,2)['data']['outcome_brief']['cost_bridge'];assert b['total_delta_huf']==1000 and b['components_huf']=={'energy':500,'maintenance':0,'other_residual':500} and not b['causal_attribution']
def test_conflicting_cost_no_bridge():
 k,w,a=make();add(w.s.a,[('energy_cost','HUF',3000)],now=2);t=w.submit(O,'c',P+': '+CASES[1][0],3);b=w.run(O,'c',t,3)['data']['outcome_brief'];assert b['cost_bridge'] is None and 'comparable_cost_breakdown' in b['evidence_gaps'] and 'current:data_quality' in b['evidence_gaps']
