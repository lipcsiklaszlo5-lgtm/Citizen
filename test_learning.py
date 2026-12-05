import json, random, copy, pytest
from pathlib import Path
from citizen import Kernel, Rejected, digest
from learning import episodes, cohort, propose_monitor, approve_monitor, advisory_alerts, discover_routes
SPEC=json.loads((Path(__file__).parent/'nyirbator.json').read_text())

def fixture(regime='stable',org='ny',typ='work',seed=42):
    k=Kernel(); k.install(org,SPEC)
    for a,r in [('m','manager'),('u','maintenance'),('g','guard')]: k.actor(org,a,r)
    rng=random.Random(seed)
    for i in range(240):
        start=i*1000+1
        # All regimes predeclared; not real-world data. 30% breach probability.
        late=rng.random()<.30
        if regime=='early': normal=rng.randint(10,65)
        elif regime=='drift' and i>=120: normal=rng.randint(170,225)
        else: normal=rng.randint(135,175)
        duration=rng.randint(320,480) if late else normal
        ident=str(i)
        if typ=='work':
            k.seed(org,ident,typ,'open',start-1); k.apply(org,'m','a'+ident,[{'action':'assign','id':ident,'params':{'assignee':'u'}}],start)
            k.apply(org,'u','b'+ident,[{'action':'complete','id':ident,'params':{'evidence':'fixture'}}],start+duration)
        else:
            k.seed(org,ident,typ,'expected',start-1); k.apply(org,'g','a'+ident,[{'action':'arrive','id':ident,'params':{'note':'fixture'}}],start)
            k.apply(org,'g','b'+ident,[{'action':'depart','id':ident}],start+duration)
    return k

def proposal(k,org='ny',typ='work',state='assigned',**kw):
    p=dict(cutoff=120000,as_of=240000,deadline=300,baseline=150,min_lead=75); p.update(kw)
    return propose_monitor(k,org,typ,state,**p)

def test_learning_stable():
    k=fixture(); a=k.anchor(); r=proposal(k); assert r['status']=='review' and r['holdout_candidate']['fp']<r['holdout_baseline']['fp']; assert r['holdout_candidate']['fn']==0 and k.anchor()==a

def test_second_workflow():
    k=fixture(typ='visit'); r=proposal(k,typ='visit',state='inside'); assert r['status']=='review' and r['holdout_candidate']['fp']<r['holdout_baseline']['fp']

def test_early_learning():
    r=proposal(fixture('early')); assert r['status']=='review' and r['threshold']<150 and r['holdout_candidate']['lead_seconds']>150

def test_drift_abstention():
    # Earlier learned threshold gets flooded by false alarms after distribution shift.
    r=proposal(fixture('drift')); assert r['status']=='abstain' and 'false alarm rate' in r['reason']

def test_sparse():
    assert proposal(fixture(),min_samples=121)['status']=='abstain'

def test_right_censor():
    assert cohort([('a',1,None),('b',900,None),('c',10,40)],0,1000,300)==[(1,301),(10,30)]

def test_future_exclusion():
    k=fixture(); a=proposal(k,as_of=180000); assert a['holdout_n']==60

def test_no_leakage():
    k=fixture(); a=proposal(k); k2=fixture('drift'); b=proposal(k2); assert a['threshold']==b['threshold'] and a['train_candidate']==b['train_candidate']

def test_org_isolation():
    k=fixture(); k.install('other',SPEC); assert proposal(k,'other')['status']=='abstain'

def test_tamper_log():
    k=fixture(); k.db.execute("UPDATE events SET hash='bad' WHERE seq=3");
    with pytest.raises(Rejected): proposal(k)

def test_approved_read_only():
    k=fixture(); r=proposal(k); d=digest(r); a=approve_monitor(k,r,d); k.seed('ny','live','work','open',240001); k.apply('ny','m','live-assign',[{'action':'assign','id':'live','params':{'assignee':'u'}}],240002); anchor=k.anchor(); alerts=advisory_alerts(k,a,240002+r['threshold'],trusted_digest=d); assert [v['id'] for v in alerts]==['live'] and k.anchor()==anchor and k._object('ny','live')['state']=='assigned'

def test_approval_modified():
    k=fixture(); r=proposal(k); d=digest(r); r['threshold']=1
    with pytest.raises(Rejected): approve_monitor(k,r,d)

def test_approval_stale():
    k=fixture(); r=proposal(k); d=digest(r); k.seed('ny','new','work','open',240001)
    with pytest.raises(Rejected): approve_monitor(k,r,d)

def test_monitor_model_upgrade():
    k=fixture(); r=proposal(k); d=digest(r); a=approve_monitor(k,r,d); spec=copy.deepcopy(SPEC); spec['version']=2; k.install('ny',spec)
    with pytest.raises(Rejected): advisory_alerts(k,a,240100,trusted_digest=d)
    assert proposal(k)['status']=='abstain'

def test_invalid_policy():
    with pytest.raises(Rejected): proposal(fixture(),min_lead=300)

def test_route_discovery():
    r=discover_routes(fixture(),'ny','work'); assert r['pairs']==[{'from':'assign','to':'complete','count':240}]


def test_monitor_rewritten_chain():
    # A different valid chain cannot be substituted for an approved history.
    k=fixture(); r=proposal(k); d=digest(r); a=approve_monitor(k,r,d); other=fixture(seed=43)
    with pytest.raises(Rejected): advisory_alerts(other,a,240100,trusted_digest=d)

def test_currently_open_episode():
    k=fixture(); k.seed('ny','openlate','work','open',240001); k.apply('ny','m','openlate-a',[{'action':'assign','id':'openlate','params':{'assignee':'u'}}],240002)
    e=episodes(k,'ny','work','assigned',241000); assert ('openlate',240002,None) in e
    assert (240002,301) in cohort(e,240001,241000,300)

def test_repeated_same_object_cycle():
    k=Kernel(); k.install('ny',SPEC); k.actor('ny','g','guard'); k.actor('ny','u','maintenance'); k.seed('ny','key','key','available',0)
    for i in range(3):
        k.apply('ny','g',f'i{i}',[{'action':'issue','id':'key','params':{'recipient':'u','evidence':'fixture'}}],10+i*20)
        k.apply('ny','g',f'r{i}',[{'action':'return','id':'key','params':{'recipient':'u','evidence':'fixture'}}],15+i*20)
    assert episodes(k,'ny','key','held',100)==[('key',10,15),('key',30,35),('key',50,55)]
