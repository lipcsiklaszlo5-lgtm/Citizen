"""Split tender, independent registers, calendar-day evidence and old-ledger replay."""
import pytest
from datetime import datetime,timezone
from citizen import Rejected
from test_hospitality import w,r,report,shift,pay,ticket,book,close,O,B,C,T
from work_demo import open_demo

def mixed(cash=2000,card=4000,shift='s',prefix='m'):
 return [pay(cash,prefix+'-cash','cash',shift),pay(card,prefix+'-card','card',shift)]

def test_split_tender(w):
 shift(w);a=ticket(w,p=mixed());assert a['total']==6000;assert ticket(w,p=mixed(),at=T+1)==a
 z=close(w,counted=12000,card=4000,at=T+1);assert z['cash_delta']==z['card_delta']==0
 d=report(w,B,T+1);assert d['daily']['net_payments_huf']==6000 and d['daily']['cash_huf']==2000 and d['daily']['card_huf']==4000 and len(d['transactions'][0]['payments'])==2

@pytest.mark.parametrize('bad',[[],mixed(2000,3999),mixed(0,6000),[pay(2000,'x'),pay(4000,'x','card')],[pay(2000,'x'),pay(4000,'y')], [pay(2000,'x'),pay(4000,'y','card','other')]])
def test_split_invalid_atomic(w,bad):
 shift(w);anchor=w.k.anchor()
 with pytest.raises(Rejected):r(w,B,'ticket',dict(id='x',category='adult',quantity=2,payment=bad))
 assert w.k.anchor()==anchor and report(w,B)['transactions']==[]

def test_refund_exact_tender(w):
 shift(w);ticket(w,p=mixed());r(w,B,'refund_approve',{'id':'ticket-1','reason':'unused'},actor='r');anchor=w.k.anchor()
 with pytest.raises(Rejected,match='original tender'):r(w,B,'refund',{'id':'ticket-1','payment':mixed(1000,5000,prefix='refund')})
 assert w.k.anchor()==anchor
 r(w,B,'refund',{'id':'ticket-1','payment':mixed(prefix='refund')});d=report(w,B);assert d['daily']['gross_payments_huf']==6000 and d['daily']['refunds_huf']==6000 and d['daily']['net_payments_huf']==0;assert close(w,counted=10000,card=0)['cash_delta']==0

def test_camp_split_partial(w):
 shift(w,C);book(w);r(w,C,'pay',{'id':'booking1','payment':mixed()});assert report(w,C)['unsettled_huf']==6000
 r(w,C,'pay',{'id':'booking1','payment':mixed(prefix='balance')},'balance');assert report(w,C)['unsettled_huf']==0

def test_register_separation(w):
 w.k.actor(O,'c2','coordinator');shift(w);r(w,B,'open',{'id':'s2','opening':20000,'register':'second'},'open2',actor='c2');ticket(w,p=mixed())
 with pytest.raises(Rejected):r(w,B,'ticket',{'id':'other','category':'adult','quantity':1,'payment':pay(3000,'wrong',shift='s2')},'wrong')
 r(w,B,'ticket',{'id':'other','category':'adult','quantity':1,'payment':pay(3000,'right',shift='s2')},'right',actor='c2');d=report(w,B);assert [s['expected'] for s in d['shifts']]==[12000,23000]
 close(w,counted=11900,card=4000);r(w,B,'close',{'id':'s2','counted':23100,'card_total':0},'close2',actor='c2');d=report(w,B)['daily'];assert d['cash_variance_huf']==0 and d['cash_shortage_huf']==d['cash_surplus_huf']==100 and d['variance_shifts']==2

def test_register_collision(w):
 w.k.actor(O,'c2','coordinator');shift(w)
 with pytest.raises(Rejected):r(w,B,'open',{'id':'s2','opening':0,'register':'main'},'open2',actor='c2')
 with pytest.raises(Rejected):r(w,B,'open',{'id':'s2','opening':0,'register':'second'},'open2')
 with pytest.raises(Rejected):r(w,B,'open',{'id':'s2','opening':0,'register':'fake'},'open2',actor='c2')

def test_midnight_and_legacy(w):
 t=int(datetime(2026,12,5,22,59,tzinfo=timezone.utc).timestamp()//60);shift(w,at=t);ticket(w,at=t);r(w,B,'admit',{'id':'ticket-1','quantity':2},at=t);r(w,B,'exit',{'id':'ticket-1','quantity':1},at=t);r(w,B,'exit',{'id':'ticket-1','quantity':1},'exit2',at=t+1)
 a=report(w,B,t)['daily'];b=report(w,B,t+1)['daily'];assert a['date']=='2026-12-05' and a['net_payments_huf']==6000 and a['exits']==1;assert b['date']=='2026-12-06' and b['net_payments_huf']==0 and b['exits']==1 and b['admissions']==0
 assert report(w,B,t+1)['net_recorded_payments_huf']==6000

def test_work_dot_daily(w):
 shift(w);ticket(w,p=mixed());tid=w.submit(O,'c','Ellenőrizd a strand pénztárát!',T);assert w.run(O,'c',tid,T)['data']['hospitality']['daily']['net_payments_huf']==6000
 w.watch(O,'c','Ellenőrizd a strand pénztárát!',1,T);assert w.tick(T+1440)[0][1]['data']['hospitality']['daily']['net_payments_huf']==0

def test_mixed_restart(w,tmp_path):
 shift(w);a=ticket(w,p=mixed());other=open_demo(tmp_path/'db');assert ticket(other,p=mixed(),at=T+1)==a;assert report(other,B,T+1)['daily']['card_huf']==4000;assert other.k.verify();other.db.close()
