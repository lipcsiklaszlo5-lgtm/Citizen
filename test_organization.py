import pytest
from dataclasses import replace
from citizen import Rejected
from organization import Observation, ShareRule, pairs, learn, evaluate, handoffs

RULE=ShareRule('gate','arrival','office','register','guest_ref',True,False,True,100)

def sample(start=0,n=30,mode='stable',tenant='city'):
    out=[]
    for i in range(start,start+n):
        a=Observation(tenant,str(i),f'{i}:a',i*2,i*200,'gate','arrival','guest_ref',f'v{i}',f'doc{i}')
        b=replace(a,event=f'{i}:b',seq=i*2+1,at=a.at+30,unit='office',stage='register',seconds=45)
        if mode=='drift' and i%2==0: b=replace(b,value='changed')
        if mode=='mixed' and i%5==0: b=replace(b,source='independent')
        out.extend([a,b])
    return out

def training(mode='stable'):
    return learn(sample(0,30)+sample(30,30,mode),'city',[RULE],cutoff=5999,validation_end=11999)

def test_learn_stable(): assert training()['proposals'][0]['status']=='review'
def test_drift_reject(): assert training('drift')['proposals'][0]['status']=='abstain'
def test_independent_provenance_reject(): assert training('mixed')['proposals'][0]['status']=='abstain'
def test_no_permission(): assert not learn(sample(0,60),'city',[],cutoff=5999,validation_end=11999)['proposals']
@pytest.mark.parametrize('rule,reason',[(replace(RULE,permitted=False),'sharing_denied'),(replace(RULE,independent=True),'independent_required'),(replace(RULE,authoritative=False),'not_authoritative'),(replace(RULE,max_age=1),'stale')])
def test_policy_gate(rule,reason): assert pairs(sample(n=1),'city',[rule])[0]['reason']==reason
@pytest.mark.parametrize('kind',['verify','correction'])
def test_independent_operation(kind):
    a,b=sample(n=1); p=pairs([a,replace(b,kind=kind)],'city',[RULE]); assert not any(r['reason']=='potential_prefill' for r in p)
def test_different_case():
    a,b=sample(n=1); assert pairs([a,replace(b,case='other')],'city',[RULE])==[]
def test_different_field():
    a,b=sample(n=1); assert pairs([a,replace(b,field='other')],'city',[RULE])==[]
def test_duplicate_rejected():
    a,b=sample(n=1)
    with pytest.raises(Rejected): pairs([a,b,b],'city',[RULE])
def test_cross_tenant_rejected():
    with pytest.raises(Rejected): pairs(sample(n=1,tenant='another'),'city',[RULE])
def test_invalid_policy():
    with pytest.raises(Rejected): pairs(sample(n=1),'city',[RULE,RULE])
def test_eval_stable():
    r=evaluate(sample(60,30),'city',[RULE],training()); assert (r['potential_prefills'],r['potential_seconds'])==(30,1350)
def test_eval_drift_retains():
    r=evaluate(sample(60,30,'drift'),'city',[RULE],training()); assert (r['potential_prefills'],r['retained'])==(15,15)
def test_eval_overlap_rejected():
    with pytest.raises(Rejected): evaluate(sample(30,30),'city',[RULE],training())
def test_changed_policy_rejected():
    with pytest.raises(Rejected): evaluate(sample(60,30),'city',[replace(RULE,max_age=200)],training())
def test_handoff(): assert handoffs(sample(n=3),'city')[0]['mean_delay']==30
def test_conflicting_third_source():
    a,b=sample(60,1); c=replace(a,event='c',seq=a.seq+1,at=a.at+10,unit='other',value='other')
    b=replace(b,seq=b.seq+1)
    assert evaluate([a,c,b],'city',[RULE],training())['potential_prefills']==0
def test_case_crossing_cutoff():
    r=learn(sample(0,60),'city',[RULE],cutoff=5805,validation_end=11999); assert r['excluded_cases']==1

def test_correction_invalidates_older_source():
    a,b=sample(n=1); c=replace(a,event='c',seq=1,at=10,unit='other',kind='correction',value='new'); b=replace(b,seq=2)
    assert not any(r['reason']=='potential_prefill' for r in pairs([a,c,b],'city',[RULE]))
def test_order_invariance():
    f=sample(0,60); assert learn(f,'city',[RULE],cutoff=5999,validation_end=11999)==learn(reversed(f),'city',[RULE],cutoff=5999,validation_end=11999)
def test_small_sample_abstains(): assert not learn(sample(0,6),'city',[RULE],cutoff=599,validation_end=1199)['proposals']
