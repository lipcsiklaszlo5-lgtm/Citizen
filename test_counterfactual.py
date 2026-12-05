import pytest
from dataclasses import replace
from counterfactual import *
from benchmark_counterfactual import FLOWS,CANDIDATES,generate

F=(Flow('f',(Stage('source','p'),Stage('target','p',allowed=('prefill',),source='source',max_age=20),Stage('check','p',independent=True)),30),)
C=Change('f','target','prefill',2,0)
def small(*cases,capacity=1,id='s'):
    return Scenario(id,tuple(cases),(('p',capacity),),(('p',10),))
def case(id='a',arrival=0,times=(3,8,2),valid=True): return Case(id,'f',arrival,times,valid)

def test_exact_baseline():
    a=simulate(F,small(case())); assert a['labor_minutes']==13 and a['modeled_cost']==130 and a['flows']['f']['mean']==13

def test_exact_prefill():
    a=simulate(F,small(case()),(C,)); assert a['labor_minutes']==7 and a['controls']=={'f/check':1} and a['applied']=={'f/target':1}

def test_invalid_evidence_fallback():
    a=simulate(F,small(case(valid=False)),(C,)); assert a['labor_minutes']==13 and a['fallbacks']=={'f/target':1}

def test_no_time_increase_from_prefill():
    a=simulate(F,small(case(times=(3,1,2))),(C,)); assert a['labor_minutes']==6

def test_expired_evidence_fallback():
    f=(replace(F[0],stages=(F[0].stages[0],replace(F[0].stages[1],max_age=2),F[0].stages[2])),)
    a=simulate(f,small(case('a'),case('b',times=(9,8,2))),(C,)); assert a['fallbacks']['f/target']>=1

def test_fifo_shared_worker():
    a=simulate(F,small(case('a'),case('b'))); assert a['labor_minutes']==26 and a['flows']['f']['p95']==26

def test_parallel_capacity():
    a=simulate(F,small(case('a'),case('b'),capacity=2)); assert a['flows']['f']['p95']==13

@pytest.mark.parametrize('bad',[Change('f','check','automate',1),Change('f','source','automate',1),Change('f','target','prefill',0),Change('f','target','prefill',2,-1),Change('x','target','prefill',2),Change('f','target','automate',1)])
def test_bad_changes(bad):
    with pytest.raises(Rejected): simulate(F,small(case()),(bad,))

def test_duplicate_change():
    with pytest.raises(Rejected): simulate(F,small(case()),(C,C))

def test_missing_source():
    f=(replace(F[0],stages=(F[0].stages[0],replace(F[0].stages[1],source='check'),F[0].stages[2])),)
    with pytest.raises(Rejected): simulate(f,small(case()),(C,))

def test_required_human_automation():
    f=(replace(F[0],stages=(replace(F[0].stages[0],allowed=('automate',)),*F[0].stages[1:])),)
    with pytest.raises(Rejected): simulate(f,small(case()),(Change('f','source','automate',1),))

def test_duplicate_case():
    with pytest.raises(Rejected): simulate(F,small(case(),case()))

def test_deadline_and_p95_guard():
    b=simulate(F,small(case())); v=simulate(F,small(case(times=(30,8,2)))); assert compare(b,v)['violations']==['f:deadline','f:p95']

def test_cost_gate():
    a=assessment(F,(small(case()),),(replace(C,daily_fee=100),)); assert not a['eligible'] and a['worst_savings']==-40

def test_automated_dependency_not_deleted():
    f=(replace(F[0],stages=(replace(F[0].stages[0],allowed=('automate',),required=False),*F[0].stages[1:])),)
    a=simulate(f,small(case()),(Change('f','source','automate',2),)); assert a['labor_minutes']==10 and a['flows']['f']['mean']==12

def test_workload_order_invariance():
    s=small(case('a'),case('b')); assert simulate(F,s,(C,))==simulate(F,replace(s,cases=s.cases[::-1]),(C,))

def test_search_and_holdout():
    tr=small(case(),id='train'); report=search(F,(tr,),(C,)); assert report['selected']==(0,)
    te=small(case(times=(3,9,2)),id='test'); assert validate_selection(F,(te,),(C,),report)['status']=='review'

def test_holdout_renamed_clone():
    tr=small(case(),id='train'); report=search(F,(tr,),(C,))
    with pytest.raises(Rejected): validate_selection(F,(replace(tr,id='test'),),(C,),report)

def test_holdout_changed_candidate():
    tr=small(case(),id='train'); report=search(F,(tr,),(C,))
    with pytest.raises(Rejected): validate_selection(F,(small(case(times=(3,9,2)),id='test'),),(replace(C,minutes=1),),report)

def test_benchmark_control_and_sparse():
    report=search(FLOWS,[generate(0,'normal'),generate(1,'peak')],CANDIDATES)
    assert all(3 not in r['ids'] for r in report['ranked']) and len(report['rejected'])==8
    assert validate_selection(FLOWS,[generate(500,'sparse')],CANDIDATES,report)['status']=='abstain'
