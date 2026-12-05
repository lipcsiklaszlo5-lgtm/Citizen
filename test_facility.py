import pytest
from citizen import Rejected
from facility import FacilityOps,KINDS
from test_urban import setup,ROUTES,RES
from urban import UrbanOps
M={('tourism','water'):('pool','m3',100,15000,12),('maintenance','power'):('depot','kWh',10,5000,10)}
O={('tourism','inspection'):('pool',12,2)}
R={**ROUTES,**{('tourism',kind):('maintenance','tech',3,60) for kind in KINDS},**{('maintenance',kind):('maintenance','tech',3,60) for kind in KINDS}}
def make(m=None,o=None):
 k,u=setup(R,RES);return k,u,FacilityOps(u,M if m is None else m,O if o is None else o)
def seed(f,vals=(100,)*8,org='tourism',mid='water'):
 v=1000;f.record(org,'c',mid,0,v,'r0',0)
 for i,x in enumerate(vals,1):v+=x;f.record(org,'c',mid,i,v,f'r{i}',i*10080)
 return v
def assess(f,w=9):return f.assess('tourism','c','water',w,w*10080)
def append(f,v,w=9):return f.record('tourism','c','water',w,v,f'r{w}',w*10080)
def kinds(f):return {x['kind'] for x in f.inbox('tourism','c')}
def test_stable():
 k,u,f=make();v=seed(f);append(f,v+100);x=assess(f);assert x['consumption']==100 and x['baseline']==100 and x['cost_minor']==10000 and not x['alerts']
def test_spike():
 k,u,f=make();v=seed(f);append(f,v+180);assert len(assess(f)['alerts'])==2 and kinds(f)=={'consumption_review','budget_review'} and k.verify()
def test_gap():
 k,u,f=make();seed(f);x=assess(f);assert x['consumption'] is None and kinds(f)=={'meter_gap_review'}
def test_reset():
 k,u,f=make();seed(f);append(f,4);assert assess(f)['cost_minor'] is None and kinds(f)=={'meter_reset_review'}
def test_short_history():
 k,u,f=make();seed(f,[100]);x=f.assess('tourism','c','water',1,10080);assert x['baseline'] is None and not x['alerts']
def test_idempotent():
 k,u,f=make();v=seed(f);assert not f.record('tourism','c','water',8,v,'r8',8*10080);append(f,v+200);a=assess(f);anchor=k.anchor();assert a==assess(f) and anchor==k.anchor()
def test_conflicting():
 k,u,f=make();v=seed(f);a=k.anchor()
 with pytest.raises(Rejected):f.record('tourism','c','water',8,v+1,'r8',8*10080)
 assert k.anchor()==a
@pytest.mark.parametrize('bad',[True,-1,1.2,float('nan')])
def test_invalid(bad):
 k,u,f=make()
 with pytest.raises(Rejected):append(f,bad)
def test_role():
 k,u,f=make()
 with pytest.raises(Rejected):f.record('tourism','r','water',0,1,'r',0)
def test_scope():
 k,u,f=make()
 with pytest.raises(Rejected):f.record('maintenance','c','water',0,1,'r',0)
def test_future():
 k,u,f=make()
 with pytest.raises(Rejected):f.record('tourism','c','water',9,1,'r',0)
def test_obligation():
 k,u,f=make();assert not f.scan_obligations('tourism','c',9,9*10080);a=f.scan_obligations('tourism','c',10,10*10080);assert len(a)==1 and f.scan_obligations('tourism','c',12,12*10080)==a and kinds(f)=={'obligation_review'}
def test_urban_lifecycle():
 k,u,f=make();seed(f);assess(f);[(j,r)]=u.offer('c',9*10080);u.accept('maintenance','c',j,9*10080);u.close('maintenance','r',j,'verified meter check',9*10080+1);assert u._job(j)['state']=='closed' and k.verify()
def test_policy_pinned():
 k,u,f=make()
 with pytest.raises(Rejected):FacilityOps(u,{},O)
def test_forgery():
 k,u,f=make()
 for ext,cat in [('facility:fake','inspect'),('fake','budget_review')]:
  with pytest.raises(Rejected):u.report('tourism','c',ext,[cat],'pool',0)
def test_future_not_used():
 k,u,f=make();v=seed(f);append(f,v+100);append(f,v+10000,10);assert assess(f)['baseline']==100 and not assess(f)['alerts']
def test_atomic_missing_route():
 k,u=setup();f=FacilityOps(u,M,O);seed(f);a=k.anchor()
 with pytest.raises(Rejected):assess(f)
 assert not f.inbox('tourism','c') and k.anchor()==a
