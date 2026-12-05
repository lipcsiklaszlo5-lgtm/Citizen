import json,pytest
from citizen import Kernel,Rejected
from urban import UrbanOps
from dispatch import Dispatch
RULES={'lighting':(('nem vilagit' , 'lampa hibas','kozvilagitas hibas'),('light',)), 'waste':(('illegalis hulladek','szemetlerakas'),('inspect','collect')), 'water':(('vizszivargas','csotores'),('water',))}
# 'nem vilagit' intentionally goes to uncertainty gate: not all negation is denial.
APPROVED={'lighting':('A lámpa hibás.','Közvilágítás hibás a téren.','Nem világít a lámpa.'),'water':('Vízszivárgás a parkban.','Csőtörés történt.','vízszivárgás'),'waste':('Illegális hulladék van itt.','Szemétlerakás a parkban.','Illegális hulladék')}
SITES={'park':{'L1','L2','W1','P1'},'pool':{'P2'}}
ROUTES={('dispatch','light'):('maintenance','tech',2,90),('dispatch','inspect'):('publicspace','inspect',3,45),('dispatch','collect'):('maintenance','tech',2,120),('dispatch','water'):('maintenance','tech',4,30)}
RES={'van':('maintenance',{'tech'},{'maintenance'}),'patrol':('publicspace',{'inspect'},{'publicspace'})}
def make(path=':memory:'):
 k=Kernel(path);spec=json.load(open('nyirbator.json'))
 for org in ('dispatch','tourism','maintenance','publicspace'):
  if not k.db.execute('SELECT 1 FROM models WHERE org=?',(org,)).fetchone():
   k.install(org,spec)
   for a,r in [('c','coordinator'),('r','reviewer'),('d','director')]:k.actor(org,a,r)
 if not k.db.execute("SELECT 1 FROM actors WHERE org='dispatch' AND id='dispatch_service'").fetchone():k.actor('dispatch','dispatch_service','coordinator')
 o=UrbanOps(k,ROUTES,RES,shared_sites={('dispatch','maintenance','park'),('dispatch','publicspace','park')},duration_estimates={c:10 for _,c in ROUTES});d=Dispatch(o,sources={'dispatch','tourism'},sites=SITES,rules=RULES,approved_texts=APPROVED);return k,o,d
@pytest.fixture
def env():return make()
def send(d,ext='1',text='A lámpa hibás.',site='park',asset='L1',now=0,episode=None,src='dispatch',actor='c'):
 return d.ingest(src,actor,ext,text,site,asset,now,episode=episode)
def count(k,table):return k.db.execute('SELECT count(*) FROM '+table).fetchone()[0]
def test_route(env):
 k,o,d=env;a=send(d);assert a['state']=='routed' and o.inbox('maintenance','c')[0]['category']=='light' and k.verify()
def test_idempotent(env):
 k,o,d=env;a=send(d);h=k.anchor();assert a==send(d) and k.anchor()==h

def test_collision(env):
 k,o,d=env;send(d);h=k.anchor()
 with pytest.raises(Rejected):send(d,text='Más szöveg')
 assert k.anchor()==h
@pytest.mark.parametrize('text,reason',[('tűz a parkban','hazard_review'),('nem történt csőtörés','uncertain_text'),('lámpa hibás és vízszivárgás','multiple_categories'),('valami furcsa','unknown_category'),('tűz és lámpa hibás','hazard_review')])
def test_hold(env,text,reason):
 k,o,d=env;a=send(d,text=text);assert a['reason']==reason and count(k,'urban_jobs')==0

def test_unknown_asset(env):
 k,o,d=env;assert send(d,asset='unknown')['reason']=='unknown_asset'
def test_verified_duplicate(env):
 k,o,d=env;a=send(d,episode='ticket1');b=send(d,'2',episode='ticket1',src='tourism',now=1);assert b['case_id']==a['case_id'] and b['state']=='linked' and count(k,'urban_jobs')==1

def test_no_unverified_merge(env):
 k,o,d=env;a=send(d);b=send(d,'2',now=1);assert b['reason']=='possible_duplicate' and b['case_id'] is None
 assert d.review('r',b['id'],2,link=a['case_id'],note='helyszínen ellenőrizve')['state']=='linked'
def test_distinct_episode(env):
 k,o,d=env;a=send(d,episode='a');b=send(d,'2',episode='b',now=1)
 with pytest.raises(Rejected):d.review('r',b['id'],2,link=a['case_id'],note='x')
 assert d.review('r',b['id'],2,note='külön ügy')['state']=='routed' and count(k,'dispatch_cases')==2

def test_different_asset(env):
 k,o,d=env;send(d);assert send(d,'2',asset='L2')['state']=='routed'
def test_old_case_not_linked(env):
 k,o,d=env;send(d);assert send(d,'2',now=121)['state']=='routed'
def test_scope(env):
 k,o,d=env;a=send(d)
 with pytest.raises(Rejected):d.status('tourism','c',a['id'])
 with pytest.raises(Rejected):send(d,'2',actor='r')
 with pytest.raises(Rejected):d.queue('d')
def test_hazard_not_routine(env):
 k,o,d=env;a=send(d,text='tűz')
 with pytest.raises(Rejected):d.review('r',a['id'],1,category='lighting',note='x')
 assert d.queue('r')[0]['reason']=='hazard_review'
def test_review_role(env):
 k,o,d=env;a=send(d,text='ismeretlen')
 with pytest.raises(Rejected):d.review('c',a['id'],1,category='lighting',note='x')
def test_review_to_route(env):
 k,o,d=env;a=send(d,text='ismeretlen');assert d.review('r',a['id'],1,category='lighting',note='verified')['state']=='routed'
def test_status_after_close(env):
 k,o,d=env;a=send(d,episode='a');[(t,r)]=o.offer('c',0,strategy='optimized');o.accept('maintenance','c',t,1);o.close('maintenance','r',t,'checked',2);assert d.status('dispatch','c',a['id'])['progress']=='completed';assert send(d,'2',episode='a',now=3)['reason']=='closed_or_future_episode'
def test_multistep(env):
 k,o,d=env;a=send(d,text='Illegális hulladék',asset='W1');[(t,r)]=o.offer('c',0);assert o._job(t)['category']=='inspect';o.accept('publicspace','c',t,0);o.close('publicspace','r',t,'verified',1);assert d.status('dispatch','c',a['id'])['progress']=='in_progress';[(t,r)]=o.offer('c',1);assert o._job(t)['category']=='collect';o.accept('maintenance','c',t,1);o.close('maintenance','r',t,'verified',2);assert d.status('dispatch','c',a['id'])['progress']=='completed'
def test_context_minimal(env):
 k,o,d=env;a=send(d,text='lámpa hibás. Kovács Péter telefonszáma 123456');assert a['state']=='review';d.review('r',a['id'],0,note='checked');j=o.inbox('maintenance','c')[0]['id'];assert d.work_context('maintenance','c',j)=={'category':'lighting','site':'park','asset':'L1'}
 assert 'Kovács' not in str(o.detail('maintenance','c',j))
 with pytest.raises(Rejected):d.work_context('tourism','c',j)
def test_context_restricted(env):
 k,o,d=env;send(d,site='pool',asset='P2',text='vízszivárgás');j=o.inbox('maintenance','c')[0]['id'];assert d.work_context('maintenance','c',j)['asset'] is None

def test_reserved(env):
 k,o,d=env
 with pytest.raises(Rejected):o.report('dispatch','c','dispatch:fake',['light'],'park',0)
def test_reopen(tmp_path):
 p=str(tmp_path/'a.db');k,o,d=make(p);a=send(d);anchor=k.anchor();k.db.close();k,o,d=make(p);assert send(d)==a and k.verify(anchor)
def test_policy(env):
 k,o,d=env
 with pytest.raises(Rejected):Dispatch(o,sources={'dispatch'},sites=SITES,rules=RULES)
@pytest.mark.parametrize('text,reason',[('A lámpa hibás volt, de tegnap megjavították.','uncertain_text'),('Füst jön a szekrényből, lámpa hibás.','hazard_review'),('A lámpa hibás?','uncertain_text'),('Vízszivárgás gyanúja merült fel.','uncertain_text')])
def test_original_counterexamples(env,text,reason):
 k,o,d=env;assert send(d,text=text)['reason']==reason and count(k,'urban_jobs')==0

def test_specific_negative_fault(env):
 k,o,d=env;assert send(d,text='Nem világít a lámpa.')['state']=='routed'
@pytest.mark.parametrize('text',['Szerintem lámpa hibás, ellenőrizni kellene.','Közvilágítás hibás, a kábel a földön van.','lámpa hibás, de semmi biztos'])
def test_free_text_only_proposal(env,text):
 k,o,d=env;a=send(d,text=text);assert a['state']=='review' and count(k,'urban_jobs')==0
