import pytest
from citizen import Rejected
from test_work import make,O,P
from work import Work
from work_demo import open_demo
from site_intelligence import demo_sites,UNITS

PREV='2026-10'
Q=P+': hogyan lehetne gazdaságosabban működtetni a Sárkányfürdőt anélkül, hogy romlana a szolgáltatások színvonala?'
VALUES={'operating_cost':11000,'energy_cost':3000,'maintenance_cost':1000,'revenue':12000,'operating_budget':10500,'security_required':60,'security_verified':50,'visits':100}
OLD={**VALUES,'operating_cost':10000,'energy_cost':2000}
def raw(site='bath',p=P,v=None,org=O):
 return ('org;site;period;metric;unit;value\n'+'\n'.join(f'{org};{site};{p};{m};{UNITS[m]};{n}' for m,n in (VALUES if v is None else v).items())).encode()
def file(site='bath',p=P,v=None,org=O):return {'name':site+'.csv','period':p,'raw':raw(site,p,v,org)}
def setup():
 k,w,a=make();return k,Work(w.u,sites=demo_sites())
def run(w,q=Q,files=(),now=3,**kw):
 t=w.submit(O,'c',q,now,files=files,**kw);return t,w.run(O,'c',t,now)

def test_site_bridge():
 k,w=setup();t,r=run(w,files=[file(),file(p=PREV,v=OLD)]);b=r['data']['site_report'];assert r['status']=='complete' and b['site']=='bath' and b['cost_bridge']['total_delta_huf']==1000 and b['cost_bridge']['components_huf']=={'energy':1000,'maintenance':0,'other_residual':0};assert b['operating_balance_huf']==1000 and b['budget_gap_huf']==500 and b['guard_gap_minutes']==10 and not b['service_quality_proven'] and not b['savings_proven'] and not b['action_authorized'];assert k.verify() and not w.u.inbox(O,'c')
def test_no_institution_fallback():
 k,w=setup();t,r=run(w);b=r['data']['site_report'];assert r['status']=='needs_input' and not b['current']['facts'] and b['operating_balance_huf'] is None and b['cost_bridge'] is None and w.s.a.report(O,'c',P,3)['current']['facts'];assert k.verify()
def test_two_sites_separate():
 k,w=setup();w.sites.ingest_many(O,'c','camp',[(P,raw('camp',v={'operating_cost':99999}))],2);t,r=run(w,files=[file()]);assert r['data']['site_report']['current']['facts']['operating_cost']['value']==11000;_,r=run(w,P+': elemezd a kempinget');assert r['data']['site_report']['current']['facts']['operating_cost']['value']==99999;assert k.verify()
@pytest.mark.parametrize('bad',[file('camp'),file(org='maintenance'),{'name':'bad.csv','period':P,'raw':b'org;period;metric;unit;value\ntourism;2026-11;energy_cost;HUF;999'}, {'name':'bad.csv','period':P,'raw':b'org;site;period;metric;unit;value\ntourism;bath;2026-11;energy_cost;EUR;999'}])
def test_atomic_scope(bad):
 k,w=setup();_,r=run(w,files=[file(),bad]);assert r['status']=='blocked' and not w.sites.snapshot(O,'c','bath',P,3)['facts'] and k.verify()
def test_conflicts():
 k,w=setup();_,r=run(w,files=[file(),file(v={'operating_cost':500})]);b=r['data']['site_report'];assert r['status']=='needs_input' and 'operating_cost' in b['current']['conflicts'] and b['operating_balance_huf'] is None and b['cost_bridge'] is None
@pytest.mark.parametrize('kind',['raw','body','delete'])
def test_tamper(kind):
 k,w=setup();w.sites.ingest_many(O,'c','bath',[(P,raw())],2)
 if kind=='delete':w.db.execute('DELETE FROM site_sources')
 else:w.db.execute(f'UPDATE site_sources SET {kind}=?',(b'bad' if kind=='raw' else '{}',))
 with pytest.raises(Rejected):w.sites.snapshot(O,'c','bath',P,3)
def test_historical_idempotence():
 k,w=setup();ids=w.sites.ingest_many(O,'c','bath',[(P,raw())],3);anchor=k.anchor();assert w.sites.ingest_many(O,'c','bath',[(P,raw())],4)==ids and k.anchor()==anchor and not w.sites.snapshot(O,'c','bath',P,2)['facts']
def test_role():
 k,w=setup();pytest.raises(Rejected,w.sites.ingest_many,O,'r','bath',[(P,raw())],2);pytest.raises(Rejected,w.sites.snapshot,'maintenance','c','bath',P,2);pytest.raises(Rejected,w.sites.snapshot,O,'c','incubator',P,2)
def test_reopen_context(tmp_path):
 path=tmp_path/'work.db';w=open_demo(path);t,r=run(w,files=[file(),file(p=PREV,v=OLD)]);w.db.close();w=open_demo(path);f,r=run(w,'Az előző hónapot is',now=4,parent=t);assert w.inspect(O,'c',f)['request']['site']=='bath' and r['data']['site_report']['period']==PREV and r['data']['site_report']['current']['facts']['operating_cost']['value']==10000 and w.k.verify();w.db.close()
def test_no_followup_scope_widen():
 k,w=setup();t,r=run(w,files=[file()]);w.language_adapter=lambda _: {'intent':'strategy','period':P};f,r=run(w,'Készíts erre intézkedési tervet',parent=t,now=4);assert r['status']=='needs_input' and r['data']['suggestion'] is None and not w.u.inbox(O,'c')
def test_inconsistent_components():
 k,w=setup();_,r=run(w,files=[file(v={**VALUES,'energy_cost':12000}),file(p=PREV,v=OLD)]);assert r['data']['site_report']['cost_bridge'] is None

def test_site_dot():
 k,w=setup();wid=w.events.create(O,'c',Q,2);w.sites.ingest_many(O,'c','camp',[(P,raw('camp'))],3);assert not w.events.tick(3);w.sites.ingest_many(O,'c','bath',[(P,raw()),(PREV,raw(p=PREV,v=OLD))],4);t,r=w.events.tick(4)[0];assert r['data']['site_report']['site']=='bath' and w.inspect(O,'c',t)['event_origin']['watch']==wid and len(w.inspect(O,'c',t)['event_origin']['events'])==2 and not w.events.tick(5) and k.verify();w.events.stop(O,'c',wid,5);w.sites.ingest_many(O,'c','bath',[(P,raw(v={'visits':200}))],6);assert not w.events.tick(6)
def test_site_dot_period_and_restart(tmp_path):
 path=tmp_path/'work.db';w=open_demo(path);wid=w.events.create(O,'c',Q,2);w.sites.ingest_many(O,'c','bath',[('2026-09',raw(p='2026-09'))],3);assert not w.events.tick(3);w.sites.ingest_many(O,'c','bath',[(P,raw())],4);w.db.close();w=open_demo(path);t,r=w.events.tick(5)[0];assert w.inspect(O,'c',t)['event_origin']['watch']==wid and r['data']['site_report']['current']['facts'];assert not w.events.tick(6) and w.k.verify();w.db.close()
