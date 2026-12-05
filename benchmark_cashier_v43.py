"""Synthetic two-drawer and camping day benchmark; no external money moves."""
import tempfile,time,json,random
from pathlib import Path
from datetime import datetime,timezone
from work_demo import open_demo
from hospitality import today
from citizen import Rejected

def run(n=20,seed=431):
 rng=random.Random(seed);started=time.perf_counter();t=int(datetime(2026,12,5,10,tzinfo=timezone.utc).timestamp()//60)
 with tempfile.TemporaryDirectory() as tmp:
  w=open_demo(Path(tmp)/'db');w.k.actor('tourism','c2','coordinator');h=w.hospitality;o='tourism';counts=dict(days=0,original_writes=0,replays=0,closed_drawers=0,mixed_payments=0,refunded=0,work_reports=0,dot_reports=0,offsetting_variances_detected=0)
  for site,text in [('bath','Ellenőrizd a strand pénztárát!'),('camp','Ellenőrizd a kemping recepcióját!')]:w.watch(o,'c',text,1,t-1)
  for i in range(n):
   at=t+1440*i;prefix=f'd{i}';p1=prefix+'a';p2=prefix+'b';p3=prefix+'c';opening=10000;part=rng.randrange(1,3000)
   def op(site,kind,args,name,actor='c'):
    req=prefix+'-'+site+'-'+name;z=h.record(o,actor,site,req,kind,args,at);anchor=w.k.anchor();assert h.record(o,actor,site,req,kind,args,at)==z and w.k.anchor()==anchor;counts['original_writes']+=1;counts['replays']+=1;return z
   def payments(shift,cash,card,ref):return [{'shift':shift,'method':'cash','amount':cash,'ref':prefix+ref+'cash'},{'shift':shift,'method':'card','amount':card,'ref':prefix+ref+'card'}]
   op('bath','open',{'id':p1,'opening':opening,'register':'main'},'open1');op('bath','open',{'id':p2,'opening':opening,'register':'second'},'open2','c2');op('camp','open',{'id':p3,'opening':opening},'open3')
   op('bath','ticket',{'id':p1,'category':'adult','quantity':1,'payment':payments(p1,part,3000-part,'a')},'sale1');op('bath','ticket',{'id':p2,'category':'adult','quantity':1,'payment':payments(p2,part,3000-part,'b')},'sale2','c2');counts['mixed_payments']+=2
   if i%4==0:
    op('bath','refund_approve',{'id':p1,'reason':'unused synthetic'},'approve','r');op('bath','refund',{'id':p1,'payment':payments(p1,part,3000-part,'refund')},'refund');counts['refunded']+=1
   else:op('bath','admit',{'id':p1,'quantity':1},'admit1');op('bath','exit',{'id':p1,'quantity':1},'exit1')
   op('bath','admit',{'id':p2,'quantity':1},'admit2','c2');op('bath','exit',{'id':p2,'quantity':1},'exit2','c2')
   op('camp','book',{'id':p3,'pitch':'P01','start':str(today(at)),'end':str(today(at+1440)),'guests':2},'book');op('camp','checkin',{'id':p3},'in');op('camp','pay',{'id':p3,'payment':payments(p3,part,6000-part,'camp')},'pay');counts['mixed_payments']+=1;op('camp','checkout',{'id':p3},'out')
   multiplier=0 if i%4==0 else 1
   for site,s,actor,cash,card,delta in [('bath',p1,'c',part*multiplier,(3000-part)*multiplier,-100),('bath',p2,'c2',part,3000-part,100),('camp',p3,'c',part,6000-part,0)]:
    z=op(site,'close',{'id':s,'counted':opening+cash+delta,'card_total':card},'close'+s,actor);assert z['cash_delta']==delta and z['card_delta']==0;counts['closed_drawers']+=1
   for site,text,expected in [('bath','Ellenőrizd a strand pénztárát!',3000*(multiplier+1)),('camp','Ellenőrizd a kemping recepcióját!',6000)]:
    tid=w.submit(o,'c',text,at,request=prefix+'-work-'+site);z=w.run(o,'c',tid,at)['data']['hospitality']['daily'];assert z['net_payments_huf']==expected;counts['work_reports']+=1
    if site=='bath':assert z['cash_variance_huf']==0 and z['cash_shortage_huf']==100 and z['cash_surplus_huf']==100 and z['variance_shifts']==2;counts['offsetting_variances_detected']+=1
   dots=w.tick(at);assert len(dots)==2;counts['dot_reports']+=2;counts['days']+=1
  assert w.k.verify();counts.update(seed=seed,audit_events=w.k.anchor()[0],chain_valid=True,seconds=round(time.perf_counter()-started,3),duplicate_writes=0,synthetic=True);w.db.close();return counts
if __name__=='__main__':print(json.dumps(run(),indent=2))
