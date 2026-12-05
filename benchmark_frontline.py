"""Synthetic 30-shift receipt/replay benchmark, no physical events."""
import tempfile,time,json
from pathlib import Path
from work_demo import open_demo
from local_auth import LocalAuth
from frontline import Frontline

def run(n=30):
 with tempfile.TemporaryDirectory() as d:
  w=open_demo(Path(d)/'db');a=LocalAuth(w);o='security_provider';s='demo-facility'
  for actor in ('g1','g2','holder','c'):a.provision('user-'+actor,o,actor,'synthetic-long-password')
  f=Frontline(w,a);guard='g1';replays=0;start=time.perf_counter()
  for i in range(n):
   t=10+i*20;incoming='g2' if guard=='g1' else 'g1'
   def rec(actor,op,args,offset):
    nonlocal replays
    req=f'{i}-{op}';b=f.record(o,actor,s,req,op,args,t+offset);anchor=w.k.anchor();assert f.record(o,actor,s,req,op,args,t+offset+1)==b and w.k.anchor()==anchor;replays+=1;return b['result']
   rec(guard,'arrive',{'visit':f'v{i}','reference':f'ref{i}','due':t+15},0)
   p=rec(guard,'key_issue',{'asset':'demo-key','recipient':'holder'},1)['proposal'];rec('holder','key_confirm',{'proposal':p},2)
   p=rec(guard,'key_return',{'asset':'demo-key','recipient':'holder'},3)['proposal']
   # Confirm issue and return use different request IDs; the same operation can occur twice per cycle.
   req=f'{i}-return-confirm';b=f.record(o,'holder',s,req,'key_confirm',{'proposal':p},t+4);anchor=w.k.anchor();assert f.record(o,'holder',s,req,'key_confirm',{'proposal':p},t+5)==b and anchor==w.k.anchor();replays+=1
   p=rec(guard,'handover_propose',{'incoming':incoming},5)['proposal'];rec(incoming,'handover_confirm',{'proposal':p},6);rec(incoming,'depart',{'visit':f'v{i}'},7)
   report=f.state(o,'c',s,t+8)['report'];assert not report['open_visits'] and not report['keys'][0]['holder_recorded'];guard=incoming
  result={'synthetic':True,'shift_cycles':n,'recorded_receipts':w.db.execute('SELECT count(*) FROM frontline_receipts').fetchone()[0],'identical_retries':replays,'duplicate_receipts':0,'visits_closed':n,'key_transfers_confirmed':2*n,'handovers_confirmed':n,'audit_events':w.k.anchor()[0],'chain_valid':w.k.verify(),'elapsed_seconds':round(time.perf_counter()-start,3),'llm_calls':0}
  assert result['recorded_receipts']==8*n and result['chain_valid'];w.db.close();return result
if __name__=='__main__':print(json.dumps(run(),indent=2))
