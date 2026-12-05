import json, math
from dataclasses import replace
from datetime import date
import pytest
from prediction import *
from benchmark_prediction import make
from citizen import Kernel

@pytest.fixture(scope='module')
def sf():
 s=make(101,'energy');return s,fit(s)

def test_forecast_length(sf):
 s,f=sf;r=forecast(s,f,180);assert len(r['dates'])==len(r['point'])==7 and r['dates'][0]=='2026-06-30'
def test_no_future_leakage(sf):
 s,f=sf; z=replace(s,values=s.values[:180]+(1e9,)*37);assert forecast(s,f,180)==forecast(z,f,180)
def test_fit_no_holdout_leakage(sf):
 s,f=sf;z=replace(s,values=s.values[:161]+(1e9,)*56);assert fit(z)==f
@pytest.mark.parametrize('model',MODELS)
def test_all_models(sf,model):
 s,f=sf;p=predict(s,180,model);assert len(p)==7 and np.all(p>=0)
@pytest.mark.parametrize('bad',[float('nan'),float('inf'),-1,True,'3'])
def test_invalid_measurement(sf,bad):
 s,f=sf
 with pytest.raises(ValueError):replace(s,values=(bad,))
def test_stale(sf):
 s,f=sf;z=replace(s,values=s.values[:177]+(None,)*3+s.values[180:]);
 with pytest.raises(ValueError):forecast(z,f,180)
def test_missing_tolerated(sf):
 s,f=sf;z=replace(s,values=s.values[:178]+(None,)+s.values[179:]);assert len(forecast(z,f,180)['point'])==7
def test_early_rejected(sf):
 s,f=sf
 with pytest.raises(ValueError):forecast(s,f,160)
def test_drift_suspends():
 s=make(101,'energy','drift');f=fit(s);r,a=advice(s,f,170,weekly_limit=1);assert r['reliability']['state']=='suspended' and [x['kind'] for x in a]==['forecast_review']
def test_unmonitored_blocks(sf):
 s,f=sf;r,a=advice(s,f,161,weekly_limit=1);assert a[0]['kind']=='forecast_review'
def test_threshold(sf):
 s,f=sf;r,a=advice(s,f,210,weekly_limit=1);assert r['reliability']['state']=='usable' and a[0]['kind']=='weekly_capacity_or_budget' and a[0]['level']=='expected'
def test_anomaly(sf):
 s,f=sf;z=replace(s,values=s.values[:-1]+(s.values[-1]*3,));r,a=advice(z,f,217);assert any(x['kind']=='measurement_anomaly' for x in a)
def setup(sf):
 s,f=sf;k=Kernel();spec=json.load(open('nyirbator.json'))
 for org in (s.org,'other'):
  k.install(org,spec);k.actor(org,'coord','coordinator');k.actor(org,'review','reviewer');k.actor(org,'review2','reviewer')
 ops=PredictionOps(k,{(s.org,s.site,s.metric):{'unit':s.unit,'owner':'review','weekly_limit':1}});return k,ops,s,f

def test_publish_idempotent(sf):
 k,ops,s,f=setup(sf);ids=ops.publish(s.org,'coord',s,f,210,210);n=k.db.execute('select count(*) from events').fetchone()[0];assert ids and ops.publish(s.org,'coord',s,f,210,210)==ids and k.db.execute('select count(*) from events').fetchone()[0]==n
 assert len(ops.inbox(s.org,'review'))==len(ids) and not ops.inbox(s.org,'review2') and not ops.inbox('other','review')
 assert k.verify()
def test_scope(sf):
 k,ops,s,f=setup(sf)
 with pytest.raises(Rejected):ops.publish('other','coord',s,f,210,210)
def test_role(sf):
 k,ops,s,f=setup(sf)
 with pytest.raises(Rejected):ops.publish(s.org,'review',s,f,210,210)
def test_unconfigured(sf):
 k,ops,s,f=setup(sf)
 with pytest.raises(Rejected):ops.publish(s.org,'coord',replace(s,site='unknown'),f,210,210)
def test_revision_collision(sf):
 k,ops,s,f=setup(sf);ops.publish(s.org,'coord',s,f,210,210);z=replace(s,values=(s.values[0]+1,)+s.values[1:]);
 with pytest.raises(ValueError):ops.publish(s.org,'coord',z,f,210,210)

def test_no_silent_resume():
 s=make(101,'energy','drift');f=fit(s);assert reliability(s,f,217)['state']=='suspended'
def test_calibration_scope(sf):
 s,f=sf
 with pytest.raises(ValueError):forecast(replace(s,site='new'),f,180)
def test_same_day_changed_after_calibration(sf):
 k,ops,s,f=setup(sf);ops.publish(s.org,'coord',s,f,210,210);z=replace(s,values=s.values[:208]+(s.values[208]+.1,)+s.values[209:]);
 with pytest.raises(Rejected):ops.publish(s.org,'coord',z,f,210,210)
