import copy, pytest
from citizen import Kernel, Rejected, digest
from operational import propose, approve_and_install, claims_from_records

def records(typ='equipment', take='checkout', back='checkin', states=('ready','used','late'), role='operator'):
    a,b,c=states
    return {'type':{typ:{'states':list(states),'initial':a,'terminal':[]}},'action':{
        take:{'type':typ,'from':[a],'to':b,'roles':[role],'required':['recipient','evidence'],'custody':'take'},
        back:{'type':typ,'from':[b,c],'to':a,'roles':[role],'required':['recipient'],'custody':'return'},
        'alert':{'type':typ,'from':[b],'to':c,'roles':['system'],'required':[],'custody':None}},
        'rule':{'timeout':{'type':typ,'state':b,'after_seconds':60,'action':'alert'}}}

def candidate(r):
    c=claims_from_records(r,'reviewed-interview'); return propose('pilot',1,c,{digest(v) for v in c})

@pytest.mark.parametrize('typ,take,back,states,role',[('key','issue','return',('available','held','overdue'),'guard'),('book','lend','return',('shelf','loan','late'),'librarian'),('medical_device','dispatch','recover',('clean','assigned','overdue'),'technician'),('vehicle','release','recover',('garage','road','late'),'dispatcher')])
def test_domain(typ,take,back,states,role):
    c=candidate(records(typ,take,back,states,role)); assert c['verification']['reachable_abstract_states']==3 and not c['errors']; k=Kernel(); approve_and_install(k,'org',c,digest(c)); k.actor('org','a',role); k.actor('org','b','recipient'); k.actor('org','system','system'); k.seed('org','x',typ,states[0],0); k.apply('org','a','1',[{'action':take,'id':'x','params':{'recipient':'b','evidence':'signature'}}],1); assert k.tick('org',61)==1; k.apply('org','a','2',[{'action':back,'id':'x','params':{'recipient':'b'}}],62); assert k._object('org','x')['state']==states[0] and k.verify()

def test_unreviewed_claim():
    c=claims_from_records(records(),'reviewed-interview'); approved={digest(x) for x in c}; c[5]['value']='invented'; r=propose('x',1,c,approved); assert r['spec'] is None and r['unknown']

def test_missing_permissions():
    c=claims_from_records(records(),'interview'); c=[x for x in c if not(x['id']=='checkout' and x['field']=='roles')]; r=propose('x',1,c,{digest(x) for x in c}); assert r['spec'] is None and 'action.checkout.roles: missing' in r['unknown']

def test_conflicting_sources():
    c=claims_from_records(records(),'interview'); c.append({'kind':'action','id':'checkout','field':'roles','value':['guest'],'source':'another interview'}); r=propose('x',1,c,{digest(x) for x in c}); assert r['spec'] is None and 'action.checkout.roles: conflicting claims' in r['errors']

def test_model_tamper_after_review():
    c=candidate(records()); old=digest(c); c['spec']['actions']['checkout']['roles']=['guest']; k=Kernel(); before=k.anchor();
    with pytest.raises(Rejected): approve_and_install(k,'org',c,old)
    assert k.anchor()==before

def test_reachable_double_custody():
    r=records(); r['action']['checkout']['from'].append('used'); c=candidate(r); assert c['spec'] is None and any('double custody' in e for e in c['errors'])

def test_return_without_custody():
    r=records(); r['action']['checkin']['from'].append('ready'); c=candidate(r); assert c['spec'] is None and any('return without custody' in e for e in c['errors'])

def test_dead_end():
    r=records(); r['action']['checkin']['from']=['used']; c=candidate(r); assert c['spec'] is None and any('dead end' in e for e in c['errors'])

def test_automation_cycle():
    r=records(); r['action']['repeat']={'type':'equipment','from':['late'],'to':'used','roles':['system'],'required':[],'custody':None}; r['rule']['repeat']={'type':'equipment','state':'late','after_seconds':1,'action':'repeat'}; c=candidate(r); assert c['spec'] is None and any('automation cycle' in e for e in c['errors'])

def test_non_custody_new_domain():
    r={'type':{'inspection':{'states':['pending','approved','completed'],'initial':'pending','terminal':['completed']}},'action':{'approve':{'type':'inspection','from':['pending'],'to':'approved','roles':['supervisor'],'required':[],'custody':None},'finish':{'type':'inspection','from':['approved'],'to':'completed','roles':['inspector'],'required':['evidence'],'custody':None}},'rule':{}}
    c=candidate(r); assert c['spec'] is not None; k=Kernel(); approve_and_install(k,'org',c,digest(c)); k.actor('org','s','supervisor'); k.actor('org','i','inspector'); k.seed('org','x','inspection','pending',0); k.apply('org','s','a',[{'action':'approve','id':'x'}],1); k.apply('org','i','b',[{'action':'finish','id':'x','params':{'evidence':'report'}}],2); assert k._object('org','x')['state']=='completed'

def test_adapter_order_independence():
    c=claims_from_records(records(),'review'); a={digest(x) for x in c}; assert digest(propose('x',1,c,a))==digest(propose('x',1,list(reversed(c)),a))

def test_upgrade_shadow_report():
    from operational import assess_upgrade
    r=records(); c=candidate(r); k=Kernel(); approve_and_install(k,'org',c,digest(c)); k.actor('org','a','operator'); k.actor('org','b','recipient'); k.seed('org','x','equipment','ready',0); k.apply('org','a','1',[{'action':'checkout','id':'x','params':{'recipient':'b','evidence':'signature'}}],1)
    r['action']['checkout']['roles']=['supervisor']; r['action']['checkin']['roles'].append('supervisor'); r['rule']['timeout']['after_seconds']=120
    claims=claims_from_records(r,'new-policy'); v2=propose('pilot',2,claims,{digest(x) for x in claims}); before=k.anchor(); report=assess_upgrade(k,'org',v2)
    assert report['new_grants']==[['checkin','supervisor'],['checkout','supervisor']] and report['rules_changed']
    assert report['historic_operations']==1 and report['counterfactual_mismatches'][0]['reasons']==['changed permission']
    assert k.anchor()==before and k.model('org')['version']==1

def test_100_adapter_permutations():
    import random
    c=claims_from_records(records(),'review'); approved={digest(x) for x in c}; expected=digest(propose('x',1,c,approved)); rng=random.Random(42)
    for _ in range(100):
        rng.shuffle(c); assert digest(propose('x',1,c,approved))==expected

def test_upgrade_review_stale():
    from operational import assess_upgrade, approve_upgrade
    r=records(); c=candidate(r); k=Kernel(); approve_and_install(k,'org',c,digest(c)); k.actor('org','a','operator'); k.actor('org','b','recipient'); k.seed('org','x','equipment','ready',0)
    r['rule']['timeout']['after_seconds']=120; claims=claims_from_records(r,'policy'); v2=propose('pilot',2,claims,{digest(x) for x in claims}); report=assess_upgrade(k,'org',v2)
    k.apply('org','a','1',[{'action':'checkout','id':'x','params':{'recipient':'b','evidence':'signature'}}],1)
    with pytest.raises(Rejected): approve_upgrade(k,'org',v2,digest(v2),digest(report))
    assert k.model('org')['version']==1
    report=assess_upgrade(k,'org',v2); approve_upgrade(k,'org',v2,digest(v2),digest(report)); assert k.model('org')['version']==2 and k._object('org','x')['holder']=='b' and k.verify()
