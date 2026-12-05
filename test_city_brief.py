import pytest
from citizen import Rejected
from test_city_scenario import make,seed,P,SITES
from test_site_intelligence import raw
from city_brief import report
Q='Készíts városvezetői döntési jelentést '+P
I='Dolgozd fel a létesítményi adatforrásokat '+P

def combined():
 return raw('bath',v={'operating_cost':10500,'operating_budget':10000})+b'\n'+b'\n'.join(raw('camp',v={'operating_cost':13000,'operating_budget':20000}).splitlines()[1:])+b'\n'
def attachment(r=None):return {'name':'portfolio.csv','period':P,'raw':combined() if r is None else r}
def run(w,q=Q,org='dispatch',actor='d',now=2,**kw):
 t=w.submit(org,actor,q,now,**kw);return t,w.run(org,actor,t,now)
def test_ingest_original_rows_and_repeat():
 k,w=make();t,r=run(w,I,'tourism','c',files=[attachment()]);assert r['status']=='complete';assert len(r['data']['portfolio_import'])==2
 f=w.sites.snapshot('tourism','c','camp',P,2)['facts'];assert f['operating_cost']['value']==13000;assert f['operating_cost']['sources'][0]['row']>3
 a=k.anchor();w.sites.ingest_portfolio('tourism','c',[(P,combined())],3);assert k.anchor()==a and k.verify()
@pytest.mark.parametrize('bad',[b'\ntourism;unknown;2026-11;operating_cost;HUF;1',b'\nmaintenance;market;2026-11;operating_cost;HUF;1',b'\ntourism;camp;2026-11;operating_cost;EUR;1'])
def test_atomic_bad_file(bad):
 k,w=make();_,r=run(w,I,'tourism','c',files=[attachment(),attachment(combined()+bad)]);assert r['status']=='blocked' and not w.sites.snapshot('tourism','c','bath',P,2)['facts'] and k.verify()
def test_no_write_by_director():
 k,w=make();pytest.raises(Rejected,w.submit,'tourism','d',I,2,files=[attachment()])
def test_brief():
 k,w=make();seed(w);t,r=run(w);b=r['data']['city_brief'];assert r['status']=='complete' and b['simulation']['scenarios'][2]['uniform_gap_huf']==2000;assert any(f['kind']=='budget_gap' for f in b['findings']);assert not b['action_authorized'] and not b['causation_proven'];assert k.verify()
def test_missing_and_conflict():
 k,w=make();seed(w,('market',));_,r=run(w);assert r['status']=='needs_input' and not r['data']['city_brief']['simulation']['scenarios']
 w.sites.ingest_many('tourism','c','bath',[(P,raw(v={'operating_cost':1}))],3);_,r=run(w,now=3);assert r['status']=='needs_input'
def test_capacity_link():
 k,w=make();seed(w);w.u.report('tourism','c','x',['inspect','restore'],'pool',1);_,r=run(w,now=100);b=r['data']['city_brief'];assert b['capacity']['open_count']==2 and any(f['kind']=='operational_review' for f in b['findings'])
def test_event_watch_cross_scope_and_no_self_loop():
 k,w=make();wid=w.events.create('dispatch','d',Q,1);w.sites.ingest_portfolio('tourism','c',[(P,combined())],2);a=w.events.tick(2);assert len(a)==1;tid,r=a[0];assert r['status']=='needs_input' and len(w.inspect('dispatch','d',tid)['event_origin']['events'])==2;assert not w.events.tick(3)
 w.sites.ingest_many('maintenance','c','market',[(P,raw('market',org='maintenance',v={'operating_cost':9500,'operating_budget':10000}))],4);assert w.events.tick(4)[0][1]['status']=='complete';assert not w.events.tick(5);w.events.stop('dispatch','d',wid,5);assert not w.events.tick(6) and k.verify()
def test_revocation():
 k,w=make();seed(w);tid,r=run(w);w.events.create('dispatch','d',Q,2);w.watch('dispatch','d',Q,1,2);w.db.execute("UPDATE actors SET role='reviewer' WHERE org='tourism' AND id='d'");w.db.commit();assert not w.history('dispatch','d') and not w.tick(3) and not w.events.tick(3);pytest.raises(Rejected,w.inspect,'dispatch','d',tid)
def test_wrong_period_no_trigger():
 k,w=make();w.events.create('dispatch','d',Q,1);w.sites.ingest_many('tourism','c','bath',[('2026-09',raw(p='2026-09'))],2);assert not w.events.tick(2)
def test_language_suggestion_not_execution():
 k,w=make();w.language_adapter=lambda _: {'intent':'city_brief','period':P};_,r=run(w,'Adj áttekintést az egész városról');assert r['status']=='needs_input' and r['data']['suggestion']==Q and 'city_brief' not in r['data']
