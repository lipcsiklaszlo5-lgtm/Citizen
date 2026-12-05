import json, copy, pathlib, pytest, time, random
from citizen import Kernel, Rejected, compile_model, discover
ROOT=pathlib.Path(__file__).parent
SPEC=json.loads((ROOT/'nyirbator.json').read_text()); LIB=json.loads((ROOT/'second.json').read_text())
def setup():
    k=Kernel(); k.install('ny',SPEC); k.install('lib',LIB)
    for org,actors in [('ny',{'g':'guard','m':'manager','u':'maintenance','p':'visitor','system':'system'}),('lib',{'l':'librarian','r':'reader','system':'system'})]:
        for id,role in actors.items(): k.actor(org,id,role)
    for id,typ,st in [('key','key','available'),('work','work','open'),('obl','obligation','pending'),('visit','visit','expected')]: k.seed('ny',id,typ,st,0)
    k.seed('lib','book','book','shelf',0); return k

def op(action,id,**params): return {'action':action,'id':id,'params':params}
def issue(k): return k.apply('ny','g','issue1',[op('issue','key',recipient='u',evidence='signed')],1)
def state(k,id,org='ny'): return k._object(org,id)['state']

def test_key_roundtrip():
    k=setup(); issue(k); assert k._object('ny','key')['holder']=='u'; k.apply('ny','g','r',[op('return','key',recipient='u',evidence='signed')],2); assert state(k,'key')=='available' and k._object('ny','key')['holder'] is None

def test_double_issue():
    k=setup(); issue(k); a=k.anchor()
    with pytest.raises(Rejected): k.apply('ny','g','issue2',[op('issue','key',recipient='p',evidence='x')],2)
    assert k.anchor()==a

def test_wrong_holder():
    k=setup(); issue(k)
    with pytest.raises(Rejected): k.apply('ny','g','r',[op('return','key',recipient='p',evidence='x')],2)
    assert state(k,'key')=='held'

def test_missing_evidence():
    k=setup()
    with pytest.raises(Rejected): k.apply('ny','g','x',[op('issue','key',recipient='u')],1)
    assert state(k,'key')=='available'

def test_wrong_role():
    k=setup()
    with pytest.raises(Rejected): k.apply('ny','p','x',[op('issue','key',recipient='u',evidence='x')],1)

def test_cross_org():
    k=setup()
    with pytest.raises(Rejected): k.apply('ny','l','x',[op('issue','key',recipient='u',evidence='x')],1)
    with pytest.raises(Rejected): k.apply('lib','l','x',[op('borrow','key',recipient='r',evidence='x')],1)

def test_atomic_batch():
    k=setup(); a=k.anchor()
    with pytest.raises(Rejected): k.apply('ny','g','x',[op('issue','key',recipient='u',evidence='x'),op('depart','visit')],1)
    assert state(k,'key')=='available' and k.anchor()==a

def test_successful_batch():
    k=setup(); k.apply('ny','g','x',[op('issue','key',recipient='u',evidence='x'),op('arrive','visit',note='contractor')],1)
    assert state(k,'key')=='held' and state(k,'visit')=='inside'

def test_idempotent():
    k=setup(); h=issue(k); a=k.anchor(); assert issue(k)==h and k.anchor()==a
    with pytest.raises(Rejected): k.apply('ny','g','issue1',[op('arrive','visit',note='x')],1)

def test_automation():
    k=setup(); issue(k); assert k.tick('ny',3600)==0; assert k.tick('ny',3601)==1; assert state(k,'key')=='overdue'; assert k.tick('ny',3601)==0; assert k.tick('ny',86400)==1; assert state(k,'obl')=='due'

def test_automation_role():
    k=setup(); issue(k)
    with pytest.raises(Rejected): k.apply('ny','system','x',[op('flag_key','key')],2)

def test_maintenance():
    k=setup(); k.apply('ny','m','x',[op('assign','work',assignee='u')],2); k.apply('ny','u','y',[op('complete','work',evidence='photo')],3); assert state(k,'work')=='closed'

def test_new_domain():
    k=setup(); k.apply('lib','l','x',[op('borrow','book',recipient='r',evidence='signature')],1); assert state(k,'book','lib')=='loan'; k.tick('lib',121); assert state(k,'book','lib')=='late'; k.apply('lib','l','y',[op('bring_back','book',recipient='r')],122); assert state(k,'book','lib')=='shelf'

def test_compatible_upgrade():
    k=setup(); issue(k); v2=copy.deepcopy(SPEC); v2['version']=2; v2['rules'][0]['after_seconds']=7200; k.install('ny',v2); assert k.model('ny')['version']==2 and state(k,'key')=='held'; assert k.tick('ny',3601)==0; assert k.tick('ny',7201)==1; assert k.verify(k.anchor())

def test_incompatible_upgrade():
    k=setup(); issue(k); v2=copy.deepcopy(SPEC); v2['version']=2; v2['types']['key'].remove('held'); del v2['actions']['issue']; del v2['actions']['flag_key']; v2['actions']['return']['from']=['overdue']; v2['rules']=v2['rules'][1:]; a=k.anchor()
    with pytest.raises(Rejected): k.install('ny',v2)
    assert k.model('ny')['version']==1 and k.anchor()==a

def test_compiler_bad_transition():
    s=copy.deepcopy(SPEC); s['actions']['issue']['to']='imagined'
    with pytest.raises(Rejected): compile_model(s)

def test_compiler_unsafe_rule():
    s=copy.deepcopy(SPEC); s['rules'][0]['action']='return'; s['actions']['return']['roles'].append('system')
    with pytest.raises(Rejected): compile_model(s)

def test_hash_tamper():
    k=setup(); issue(k); a=k.anchor(); assert k.verify(a); k.db.execute("UPDATE events SET body='{}' WHERE seq=3"); assert not k.verify(a)

def test_hash_truncation():
    k=setup(); issue(k); a=k.anchor(); k.db.execute('DELETE FROM events WHERE seq=?',(a[0],)); assert k.verify() and not k.verify(a)

def test_discover_heldout():
    train=[{'action':'x','before':'a','after':'b'},{'action':'y','before':'b','after':'c'}]*5; d=discover(train)
    assert all((t['before'],t['after']) in d[t['action']] for t in train[:2]); assert ('a','c') not in d['x']; assert 'roles' not in d

def test_mine_bottleneck():
    k=setup()
    for i in range(5):
        k.seed('ny',f'w{i}','work','open',0); k.apply('ny','m',f'a{i}',[op('assign',f'w{i}',assignee='u')],10); k.apply('ny','u',f'c{i}',[op('complete',f'w{i}',evidence='photo')],1000+i*10)
    m=k.mine('ny'); assert m['slow_transitions'][0]['action']=='complete' and m['slow_transitions'][0]['mean_seconds']==1010; assert m['observed_transitions']['complete']==[('assigned','closed')]

def test_persist(tmp_path):
    p=tmp_path/'data.db'; k=Kernel(p); k.install('ny',SPEC); k.actor('ny','g','guard'); k.seed('ny','key','key','available',0); a=k.anchor(); k.db.close(); k=Kernel(p); assert k.verify(a) and state(k,'key')=='available'

def test_random_invalid_commands():
    k=setup(); issue(k); a=k.anchor(); rng=random.Random(42)
    for i in range(250):
        typ=rng.randrange(4)
        actor,action,params=[('p','return',{'recipient':'u','evidence':'x'}),('g','issue',{'recipient':'u','evidence':'x'}),('g','return',{'recipient':'p','evidence':'x'}),('g','return',{'recipient':'u'})][typ]
        with pytest.raises(Rejected): k.apply('ny',actor,f'invalid{i}',[op(action,'key',**params)],2)
    assert k.anchor()==a and state(k,'key')=='held'
