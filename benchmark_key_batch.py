"""Synthetic three-key custody, single PIN verification per batch, exact replays."""
import tempfile,time,json
from pathlib import Path
from work_demo import open_demo
from local_auth import LocalAuth
from frontline import Frontline

def run():
 with tempfile.TemporaryDirectory() as d:
  w=open_demo(Path(d)/'db');a=LocalAuth(w);f=Frontline(w,a);o='security_provider';s='demo-facility';sec=w.u.security_ops
  for actor in ('g1','holder'):a.provision('demo-'+actor,o,actor,'synthetic-password-only')
  f.pins.set(o,'holder','0739');assets=['demo-key','second','third']
  for k in assets[1:]:sec.seed(o,s,k,'g1')
  sec.key_policy.enable(o,s,5)
  for k in assets:sec.key_policy.grant(o,s,k,'holder',6)
  attempts=[0];old=f.pins.verify_attempt
  def verify(*args):
   attempts[0]+=1;return old(*args)
  f.pins.verify_attempt=verify
  start=time.perf_counter();retries=transfers=0
  for i in range(30):
   for j,op in enumerate(('key_issue','key_return')):
    x={'keys':[{'asset':k,'revision':i*2+j} for k in assets]}
    if j==0:x['recipient']='holder'
    req=f'cycle-{i}-{j}';t=10+i*2+j
    result=f.pin_batch(o,'g1',s,req,op,x,'0739',t);assert result['result']['count']==3;transfers+=3
    assert f.pin_batch(o,'g1',s,req,op,x,None,t)==result;retries+=1
   assert all(sec._asset(o,s,k)['holder'] is None for k in assets)
  result={'cycles':30,'keys_per_batch':3,'confirmed_transfers':transfers,'pin_verifications':attempts[0],'replayed_receipts':retries,'unique_receipts':w.db.execute('SELECT count(*) FROM frontline_receipts').fetchone()[0],'audit_valid':w.k.verify(),'events':w.db.execute('SELECT count(*) FROM events').fetchone()[0],'elapsed_s':round(time.perf_counter()-start,3),'llm_calls':0}
  w.db.close();return result
if __name__=='__main__':print(json.dumps(run(),indent=2))
