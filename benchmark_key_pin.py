"""Synthetic repeated same-session PIN custody cycles, no PINs in output."""
import tempfile,time,json
from pathlib import Path
from work_demo import open_demo
from local_auth import LocalAuth
from frontline import Frontline
from citizen import Rejected

def run():
 with tempfile.TemporaryDirectory() as d:
  w=open_demo(Path(d)/'db');a=LocalAuth(w);f=Frontline(w,a);o='security_provider';s='demo-facility'
  for actor in ('g1','holder'):a.provision('demo-'+actor,o,actor,'synthetic-password-only')
  f.pins.set(o,'holder','0739');start=time.perf_counter();retries=0;transfers=0
  for i in range(30):
   for j,op in enumerate(('key_issue','key_return')):
    x={'asset':'demo-key','revision':i*2+j}
    if j==0:x['recipient']='holder'
    req=f'cycle-{i}-{j}';t=10+i*2+j
    result=f.pin_transfer(o,'g1',s,req,op,x,'0739',t);assert result['result']['confirmed'];transfers+=1
    assert f.pin_transfer(o,'g1',s,req,op,x,None,t)==result;retries+=1
   assert w.u.security_ops._asset(o,s,'demo-key')['holder'] is None
  result={'cycles':30,'confirmed_transfers':transfers,'replayed_receipts':retries,'unique_receipts':w.db.execute('SELECT count(*) FROM frontline_receipts').fetchone()[0],'final_revision':w.u.security_ops._asset(o,s,'demo-key')['rev'],'audit_valid':w.k.verify(),'events':w.db.execute('SELECT count(*) FROM events').fetchone()[0],'elapsed_s':round(time.perf_counter()-start,3),'llm_calls':0}
  w.db.close();return result
if __name__=='__main__':print(json.dumps(run(),indent=2))
