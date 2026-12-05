import json,pytest
from pathlib import Path
from citizen import Kernel,Rejected,digest
from cityops import CityOps
from discovery import narrative,reconcile

def setup():
 k=Kernel(); s=json.loads(Path(__file__).with_name('nyirbator.json').read_text())
 for org in ('varos','kultura','turizmus'):
  k.install(org,s)
  for actor,role in [('c','coordinator'),('r','reviewer'),('r2','reviewer'),('d','director'),('g','guard')]:k.actor(org,actor,role)
 return k,CityOps(k)
def rec(role,source,org='varos',amount=1000):return dict(role=role,source=source,org=org,date='2026-01-01',amount=amount,site='piac',work='villany',vendor='a',sha256=digest(source))
def case(org='varos',amount=1000,missing=False):
 return reconcile([rec('request','a',org),rec('order','b',org),rec('completion','c',org)]+([] if missing else [rec('invoice','d',org,amount)]))['cases'][0]
def import_case(k,o,c=None):return o.ingest('varos','c',[c or case()],1)[0]
def attest(c):return {digest(r):'independent reference '+r['source'] for r in c['records'] if r['role']!='request'}
@pytest.mark.parametrize('word',['Nem történt teljesítés','Elmaradt a teljesítés','A teljesítés meghiúsult','Tervezett teljesítés','Ha megtörténik a teljesítés'])
def test_negative(word):
 r,e=narrative('Városüzemeltetési iroda, Városi Piac, világítás javítása, Fiktív Alfa Kft. '+word+' 2026.01.01. 1000 Ft','p');assert not r and e['reason']=='uncertain_or_negative_narrative'
def test_idempotent():
 k,o=setup();t=import_case(k,o);a=k.anchor();assert import_case(k,o)==t and k.anchor()==a
@pytest.mark.parametrize('c,reason',[(case(),'identity_confirmation'),(case(amount=1001),'conflict'),(case(missing=True),'missing')])
def test_routes(c,reason):
 k,o=setup();t=import_case(k,o,c);assert o._task('varos',t)['reason']==reason and o._task('varos',t)['state']=='open';assert k.verify()
def test_ambiguous():
 k,o=setup();c=case();c['ambiguous_sources']=['another'];assert o._task('varos',import_case(k,o,c))['reason']=='ambiguous'
def test_no_automatic_identity():
 k,o=setup();t=import_case(k,o);o.assign('varos','c',t,'r',2);rev=o._task('varos',t)['rev'];a=k.anchor()
 with pytest.raises(Rejected):o.review('varos','r',t,rev,'identity_attested',{},'review',3)
 assert k.anchor()==a and o._task('varos',t)['state']=='assigned'
def test_attestation():
 k,o=setup();c=case();t=import_case(k,o,c);o.assign('varos','c',t,'r',2);o.review('varos','r',t,o._task('varos',t)['rev'],'identity_attested',attest(c),'human confirmation',3)
 assert o._task('varos',t)['state']=='identity_attested' and o.graph('varos','d')['financial_authorizations']==0 and k.verify()
@pytest.mark.parametrize('actor',['c','r2','g'])
def test_wrong_reviewer(actor):
 k,o=setup();t=import_case(k,o);o.assign('varos','c',t,'r',2)
 with pytest.raises(Rejected):o.review('varos',actor,t,o._task('varos',t)['rev'],'rejected',{},'review',3)
def test_conflict_cannot_attest():
 k,o=setup();c=case(amount=1001);t=import_case(k,o,c);o.assign('varos','c',t,'r',2)
 with pytest.raises(Rejected):o.review('varos','r',t,o._task('varos',t)['rev'],'identity_attested',attest(c),'review',3)
def test_revision():
 k,o=setup();t=import_case(k,o);o.assign('varos','c',t,'r',2);t2=o.ingest('varos','c',[case(amount=1001)],3)[0];assert t2!=t and o._task('varos',t)['state']=='superseded'
 with pytest.raises(Rejected):o.review('varos','r',t,o._task('varos',t)['rev'],'rejected',{},'review',4)
 with pytest.raises(Rejected):import_case(k,o)
def test_batch_atomic():
 k,o=setup();a=k.anchor()
 with pytest.raises(Rejected):o.ingest('varos','c',[case(),case('kultura')],1)
 assert k.anchor()==a and not o.overview('d',['varos'])['varos']
def test_cross_scope():
 k,o=setup();t=import_case(k,o)
 with pytest.raises(Rejected):o.assign('kultura','c',t,'r',2)
 assert not any(n['type']=='Case' for n in o.graph('kultura','d')['nodes'])
def test_overview_authorization():
 k,o=setup();import_case(k,o);k.actor('varos','only','director')
 with pytest.raises(Rejected):o.overview('only',['varos','kultura'])
 assert o.overview('d',['varos','kultura'])=={'kultura':{},'varos':{'open':1}}
def test_unauthorized_ingest():
 k,o=setup()
 with pytest.raises(Rejected):o.ingest('varos','g',[case()],1)
def test_graph():
 k,o=setup();t=import_case(k,o);o.assign('varos','c',t,'r',2);g=o.graph('varos','d');assert {'Case','Evidence','Facility','Supplier','Activity','Organization','Task','Actor'}=={n['type'] for n in g['nodes']};assert len([e for e in g['edges'] if e['type']=='candidate_evidence'])==3

def test_orphan_indistinguishable():
 k,o=setup();c=case();c['records'][-1]['source']='unrelated invoice';t=import_case(k,o,c);assert o._task('varos',t)['state']=='open';assert o.graph('varos','d')['financial_authorizations']==0

def test_tamper_snapshot():
 k,o=setup();import_case(k,o);k.db.execute("UPDATE city_cases SET body='{}'")
 with pytest.raises(Rejected):o.graph('varos','d')

def test_handoff():
 k,o=setup();o=CityOps(k,[('varos','kultura')]);t=import_case(k,o);h=o.refer('varos','c',t,'kultura',2);a=k.anchor();assert o.refer('varos','c',t,'kultura',2)==h and k.anchor()==a
 assert o.inbox('kultura','c')==[{'id':h,'src':'varos','reason':'identity_confirmation','state':'pending'}]
 assert not o.inbox('turizmus','c');o.accept('kultura','c',h,3);assert o.inbox('kultura','d')[0]['state']=='accepted' and k.verify()
def test_handoff_no_route():
 k,o=setup();t=import_case(k,o);a=k.anchor()
 with pytest.raises(Rejected):o.refer('varos','c',t,'kultura',2)
 assert k.anchor()==a
def test_handoff_scope():
 k,o=setup();o=CityOps(k,[('varos','kultura')]);t=import_case(k,o);h=o.refer('varos','c',t,'kultura',2)
 with pytest.raises(Rejected):o.accept('turizmus','c',h,3)
 with pytest.raises(Rejected):o.accept('kultura','g',h,3)
 assert o.inbox('kultura','c')[0]['state']=='pending'
def test_handoff_stale():
 k,o=setup();o=CityOps(k,[('varos','kultura')]);t=import_case(k,o);h=o.refer('varos','c',t,'kultura',2);o.ingest('varos','c',[case(amount=1001)],3)
 with pytest.raises(Rejected):o.accept('kultura','c',h,4)
 assert o.inbox('kultura','c')[0]['state']=='superseded'
