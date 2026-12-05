import pytest
from datetime import datetime,timezone
from citizen import Rejected
from work_demo import open_demo
from hospitality import today
O='tourism';B='bath';C='camp';T=int(datetime(2026,12,5,10,tzinfo=timezone.utc).timestamp()//60)
@pytest.fixture
def w(tmp_path):
 w=open_demo(tmp_path/'db');yield w;w.db.close()
def r(w,site,op,args,req=None,actor='c',at=T):return w.hospitality.record(O,actor,site,req or op,op,args,at)
def report(w,site,at=T):return w.hospitality.report(O,'c',site,at)
def shift(w,site=B,id='s',opening=10000,req=None,at=T):return r(w,site,'open',{'id':id,'opening':opening},req,at=at)
def pay(amount,ref='receipt-1',method='cash',shift='s'):return dict(amount=amount,ref=ref,method=method,shift=shift)
def ticket(w,req='ticket',id='ticket-1',qty=2,cat='adult',p=None,at=T):return r(w,B,'ticket',dict(id=id,category=cat,quantity=qty,payment=p or pay(6000)),req,at=at)
def book(w,id='booking1',pitch='P01',start='2026-12-05',end='2026-12-07',req='book',guests=2,at=T):return r(w,C,'book',dict(id=id,pitch=pitch,start=start,end=end,guests=guests),req,at=at)
def close(w,site=B,counted=16000,card=0,id='s',req='close',at=T):return r(w,site,'close',dict(id=id,counted=counted,card_total=card),req,at=at)

def test_cash_round_trip(w):
 shift(w);a=ticket(w);b=close(w);d=report(w,B);assert a['total']==6000 and b['cash_delta']==0 and d['net_recorded_payments_huf']==6000 and d['shifts'][0]['expected']==16000 and w.k.verify()
def test_two_sites_separate(w):
 shift(w);shift(w,C,req='camp-open');book(w);r(w,C,'pay',{'id':'booking1','payment':pay(3000,ref='camp-1',method='card')});ticket(w);assert report(w,B)['net_recorded_payments_huf']==6000 and report(w,C)['unsettled_huf']==9000;assert report(w,C)['shifts'][0]['expected']==10000

def test_retry(w):
 shift(w);a=ticket(w);anchor=w.k.anchor();assert ticket(w,at=T+1)==a and w.k.anchor()==anchor
 with pytest.raises(Rejected,match='collision'):ticket(w,qty=3,p=pay(9000),at=T+1)

def test_payment_ref_cross_site(w):
 shift(w);shift(w,C,req='camp-open');ticket(w);book(w);anchor=w.k.anchor()
 with pytest.raises(Rejected,match='duplicate payment'):r(w,C,'pay',{'id':'booking1','payment':pay(1000)})
 assert anchor==w.k.anchor() and report(w,C)['unsettled_huf']==12000

@pytest.mark.parametrize('bad',[0,-1,True,6000.0,5999,6001])
def test_invalid_payment(w,bad):
 shift(w);anchor=w.k.anchor()
 with pytest.raises(Rejected):ticket(w,p=pay(bad))
 assert w.k.anchor()==anchor and report(w,B)['transactions']==[]

def test_shift_conflict(w):
 shift(w)
 with pytest.raises(Rejected):shift(w,id='s2',req='open2')
 close(w,counted=10000)
 with pytest.raises(Rejected):ticket(w)
 shift(w,id='s2',req='open2');ticket(w,p=pay(6000,shift='s2'))

def test_variance_review(w):
 shift(w);ticket(w);b=close(w,counted=15900,card=50);assert b['cash_delta']==-100 and b['card_delta']==50 and report(w,B)['unreviewed_variances']==['s']
 with pytest.raises(Rejected):r(w,B,'review_close',{'id':'s','reason':'review'})
 r(w,B,'review_close',{'id':'s','reason':'verified counted discrepancy'},actor='r');assert report(w,B)['unreviewed_variances']==[] and report(w,B)['shifts'][0]['cash_delta']==-100

def test_camp_lifecycle_unpaid_departure(w):
 shift(w,C);book(w);r(w,C,'checkin',{'id':'booking1'});r(w,C,'pay',{'id':'booking1','payment':pay(5000)});r(w,C,'checkout',{'id':'booking1'});d=report(w,C);assert d['unsettled_huf']==7000 and d['transactions'][0]['status']=='checked_out';r(w,C,'pay',{'id':'booking1','payment':pay(7000,'ref2','card')},'pay2');assert report(w,C)['unsettled_huf']==0

def test_booking_collision(w):
 book(w)
 with pytest.raises(Rejected,match='pitch unavailable'):book(w,id='b2',req='b2',start='2026-12-06',end='2026-12-08')
 book(w,id='b2',req='b2',start='2026-12-07',end='2026-12-08');assert len(report(w,C)['transactions'])==2

def test_extend_collision(w):
 book(w);book(w,id='b2',req='b2',start='2026-12-07',end='2026-12-08');anchor=w.k.anchor()
 with pytest.raises(Rejected):r(w,C,'extend',{'id':'booking1','end':'2026-12-08'})
 assert w.k.anchor()==anchor

def test_extend_price(w):
 book(w);r(w,C,'extend',{'id':'booking1','end':'2026-12-08'});assert report(w,C)['unsettled_huf']==18000

def test_no_show_and_late_exit(w):
 book(w);book(w,id='b2',pitch='P02',req='b2');r(w,C,'checkin',{'id':'booking1'});d=report(w,C,T+3*1440);assert d['no_shows']==['b2'] and d['overdue_stays']==['booking1']

def test_overdue_occupant_blocks_arrival(w):
 book(w);r(w,C,'checkin',{'id':'booking1'});book(w,id='b2',req='b2',start='2026-12-07',end='2026-12-08');at=T+2*1440
 with pytest.raises(Rejected,match='occupied'):r(w,C,'checkin',{'id':'b2'},'checkin2',at=at)
 r(w,C,'checkout',{'id':'booking1'},at=at);r(w,C,'checkin',{'id':'b2'},'checkin2',at=at)

def test_cancellation(w):
 book(w);r(w,C,'cancel',{'id':'booking1','reason':'cancelled'});assert report(w,C)['unsettled_huf']==0;book(w,id='b2',req='b2')

def test_paid_cancellation_rejected(w):
 shift(w,C);book(w);r(w,C,'pay',{'id':'booking1','payment':pay(1000)})
 with pytest.raises(Rejected):r(w,C,'cancel',{'id':'booking1','reason':'cancelled'})

def test_refund_approval_and_recording(w):
 shift(w);ticket(w)
 with pytest.raises(Rejected):r(w,B,'refund',{'id':'ticket-1','payment':pay(6000,'ref2')})
 r(w,B,'refund_approve',{'id':'ticket-1','reason':'confirmed external refund needed'},actor='r');r(w,B,'refund',{'id':'ticket-1','payment':pay(6000,'ref2')});assert report(w,B)['net_recorded_payments_huf']==0 and report(w,B)['shifts'][0]['expected']==10000 and report(w,B)['transactions'][0]['status']=='refunded'
 with pytest.raises(Rejected):r(w,B,'refund',{'id':'ticket-1','payment':pay(6000,'ref3')},'refund2')

def test_card_refund_later_shift(w):
 shift(w);ticket(w,p=pay(6000,method='card'));close(w,counted=10000,card=6000);shift(w,id='s2',req='open2');r(w,B,'refund_approve',{'id':'ticket-1','reason':'confirmed'},actor='r');r(w,B,'refund',{'id':'ticket-1','payment':pay(6000,'ref2','card','s2')});assert close(w,id='s2',req='close2',counted=10000,card=-6000)['card_delta']==0

def test_scope(w):
 with pytest.raises(Rejected):w.hospitality.report('maintenance','c','bath',T)
 with pytest.raises(Rejected):r(w,B,'open',{'id':'s','opening':0},actor='r')
 with pytest.raises(Rejected):w.submit('maintenance','c','Ellenőrizd a strand pénztárát!',T)

def test_work_dot(w):
 shift(w);ticket(w);t=w.submit(O,'c','Ellenőrizd a strand pénztárát!',T);res=w.run(O,'c',t,T);assert res['data']['hospitality']['net_recorded_payments_huf']==6000
 w.watch(O,'c','Ellenőrizd a kemping recepcióját!',1,T);assert w.tick(T+1)[0][1]['data']['hospitality']['site']=='camp'

def test_restart_and_audit(w,tmp_path):
 shift(w);ticket(w);other=open_demo(tmp_path/'db');assert report(other,B)['net_recorded_payments_huf']==6000;assert ticket(other,at=T+1)==ticket(w);other.db.close();w.db.execute("UPDATE events SET body='{}' WHERE request LIKE 'hospitality:%'");w.db.commit()
 with pytest.raises(Rejected,match='integrity'):report(w,B)

def test_rollback(w,monkeypatch):
 shift(w);a=w.k.anchor();orig=w.k._append
 def fail(*args):orig(*args);raise RuntimeError('write interrupted')
 monkeypatch.setattr(w.k,'_append',fail)
 with pytest.raises(RuntimeError):ticket(w)
 assert w.k.anchor()==a and not report(w,B)['transactions']

def test_admission_not_equal_sale(w):
 shift(w);ticket(w);assert report(w,B)['recorded_inside_count']==0
 r(w,B,'admit',{'id':'ticket-1','quantity':1});assert report(w,B)['recorded_inside_count']==1
 with pytest.raises(Rejected):r(w,B,'exit',{'id':'ticket-1','quantity':2})
 with pytest.raises(Rejected):r(w,B,'admit',{'id':'ticket-1','quantity':2},'another')
 r(w,B,'exit',{'id':'ticket-1','quantity':1});assert report(w,B)['recorded_inside_count']==0
 with pytest.raises(Rejected):r(w,B,'refund_approve',{'id':'ticket-1','reason':'used'},actor='r')

def test_admit_expired_and_refund_pending(w):
 shift(w);ticket(w);r(w,B,'refund_approve',{'id':'ticket-1','reason':'review'},actor='r')
 with pytest.raises(Rejected):r(w,B,'admit',{'id':'ticket-1','quantity':1})
 ticket(w,req='ticket2',id='ticket2',p=pay(6000,'ref2'))
 with pytest.raises(Rejected):r(w,B,'admit',{'id':'ticket2','quantity':1},at=T+1440)

def test_late_arrival(w):
 book(w);assert report(w,C,T+1440)['no_shows']==['booking1'];r(w,C,'checkin',{'id':'booking1'},at=T+1440);assert report(w,C,T+1440)['no_shows']==[]

def test_departed_unpaid_distinct_from_future(w):
 book(w);assert report(w,C)['departed_unpaid_huf']==0;r(w,C,'checkin',{'id':'booking1'});r(w,C,'checkout',{'id':'booking1'});assert report(w,C)['departed_unpaid_huf']==12000
