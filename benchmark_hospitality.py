"""Deterministic synthetic end-to-end reception and cash reconciliation benchmark."""
import json,time,tempfile,random
from datetime import datetime,timezone
from pathlib import Path
from work_demo import open_demo
from hospitality import today
from citizen import Rejected

def run(n=30,seed=421):
 rng=random.Random(seed);started=time.perf_counter();t=int(datetime(2026,12,5,10,tzinfo=timezone.utc).timestamp()//60)
 with tempfile.TemporaryDirectory() as d:
  w=open_demo(Path(d)/'db');h=w.hospitality;o='tourism';counts=dict(cycles=0,original_writes=0,replays=0,tickets=0,admissions=0,exits=0,bookings=0,departures=0,payment_records=0,refunds=0,closed_shifts=0,reviewed_variances=0,overlap_rejections=0,work_reports=0,dot_reports=0)
  for site,text in [('bath','Ellenőrizd a strand pénztárát!'),('camp','Ellenőrizd a kemping recepcióját!')]:w.watch(o,'c',text,1,t-1)
  for i in range(n):
   at=t+1440*i;prefix=f'c{i}';opening=10000;qty=rng.randint(1,5);amount=qty*3000;method=rng.choice(['card','cash']);err=100 if i%3==0 else 0
   def op(site,kind,args,name,actor='c'):
    req=prefix+'-'+site+'-'+name;z=h.record(o,actor,site,req,kind,args,at);anchor=w.k.anchor();assert h.record(o,actor,site,req,kind,args,at)==z and w.k.anchor()==anchor;counts['original_writes']+=1;counts['replays']+=1;return z
   for site in ('bath','camp'):op(site,'open',{'id':prefix,'opening':opening},'open')
   p={'shift':prefix,'method':method,'amount':amount,'ref':prefix+'-bath-sale'};op('bath','ticket',{'id':prefix,'category':'adult','quantity':qty,'payment':p},'ticket');counts['tickets']+=qty;counts['payment_records']+=1
   refund=i%3==0
   if refund:
    op('bath','refund_approve',{'id':prefix,'reason':'synthetic unused ticket'},'approval','r');op('bath','refund',{'id':prefix,'payment':{**p,'ref':prefix+'-bath-refund'}},'refund');counts['refunds']+=1;counts['payment_records']+=1
   else:
    op('bath','admit',{'id':prefix,'quantity':qty},'admit');op('bath','exit',{'id':prefix,'quantity':qty},'exit');counts['admissions']+=qty;counts['exits']+=qty
   start=str(today(at));end=str(today(at+1440));b={'id':prefix,'pitch':'P01','start':start,'end':end,'guests':rng.randint(1,4)};op('camp','book',b,'book');counts['bookings']+=1
   anchor=w.k.anchor()
   try:h.record(o,'c','camp',prefix+'-overlap','book',{**b,'id':prefix+'-overlap'},at)
   except Rejected:counts['overlap_rejections']+=1
   else:raise AssertionError('overlap accepted')
   assert w.k.anchor()==anchor
   op('camp','checkin',{'id':prefix},'checkin');part=rng.randint(1,5999)
   for name,value,m in [('partial',part,'cash'),('balance',6000-part,'card')]:op('camp','pay',{'id':prefix,'payment':{'shift':prefix,'amount':value,'method':m,'ref':prefix+'-'+name}},name);counts['payment_records']+=1
   op('camp','checkout',{'id':prefix},'checkout');counts['departures']+=1
   net=0 if refund else amount
   for site,cash,card,delta in [('bath',opening+(net if method=='cash' else 0),net if method=='card' else 0,err),('camp',opening+part,6000-part,0)]:
    z=op(site,'close',{'id':prefix,'counted':cash-delta,'card_total':card},'close');assert z['cash_delta']==-delta and z['card_delta']==0;counts['closed_shifts']+=1
    if delta:op(site,'review_close',{'id':prefix,'reason':'synthetic variance reviewed'},'review','r');counts['reviewed_variances']+=1
   for site,text in [('bath','Ellenőrizd a strand pénztárát!'),('camp','Ellenőrizd a kemping recepcióját!')]:
    tid=w.submit(o,'c',text,at,request=prefix+'-work-'+site);res=w.run(o,'c',tid,at);assert res['data']['hospitality']['site']==site;counts['work_reports']+=1
   out=w.tick(at);assert len(out)==2;counts['dot_reports']+=len(out)
   bath=h.report(o,'c','bath',at);camp=h.report(o,'c','camp',at);assert bath['recorded_inside_count']==0 and camp['unsettled_huf']==0 and not camp['overdue_stays'] and not bath['unreviewed_variances'];counts['cycles']+=1
  assert w.k.verify();counts.update(seed=seed,audit_events=w.k.anchor()[0],chain_valid=True,seconds=round(time.perf_counter()-started,3),llm_calls=0,duplicate_writes=0,synthetic=True);w.db.close();return counts
if __name__=='__main__':print(json.dumps(run(),indent=2))
