"""Synthetic daily shift/maintenance/municipal workload, replayable without LLM."""
import json,time,random
from nyirbator_security import demo
from work import Work
from city_capacity import COMMAND

def run(seed=3501,cycles=30):
 rng=random.Random(seed);started=time.perf_counter();k,u,s,_=demo(contract_review=True);w=Work(u);metrics={'cycles':cycles,'key_transfers':0,'handovers':0,'source_notes':0,'duplicate_route_retries':0,'work_reports':0,'closed_jobs':0,'candidate_sets_match_priority':0,'overdue_jobs_seen':0,'hidden_evidence_leaks':0};guard='g1';site='demo-facility';org='security_provider'
 for i in range(cycles):
  t=i*1000;incoming='g2' if guard=='g1' else 'g1';p=s.propose(org,guard,site,'demo-key','holder','issue',t);s.confirm(org,'holder',p,t+1);p=s.propose(org,guard,site,'demo-key','holder','return',t+2);s.confirm(org,'holder',p,t+3);metrics['key_transfers']+=2
  s.note(org,guard,site,f'maint-{i}','maintenance','private-evidence',t+4);a=s.route(org,'c',site,f'maint-{i}',t+5);assert s.route(org,'c',site,f'maint-{i}',t+6)==a;metrics['duplicate_route_retries']+=1
  s.note('dispatch','c','demo-public',f'waste-{i}','waste','private-evidence',t+5);s.route('dispatch','c','demo-public',f'waste-{i}',t+6);metrics['source_notes']+=2
  h=s.propose_handover(org,guard,incoming,site,t+7);s.confirm_handover(org,incoming,h,t+8);guard=incoming;metrics['handovers']+=1
  now=t+rng.choice([9,130,250,500]);req=w.submit('dispatch','d',COMMAND,now,request=f'cycle-{i}');out=w.run('dispatch','d',req,now)['data']['city_capacity'];metrics['work_reports']+=1;metrics['overdue_jobs_seen']+=out['overdue_count'];metrics['hidden_evidence_leaks']+=int('private-evidence' in json.dumps(out));assert out['open_count']==3 and not out['action_authorized'];expected={(x['job'],x['resource']) for x in out['candidate_offers']};actual=u.offer('c',now);assert set(actual)==expected;metrics['candidate_sets_match_priority']+=1
  while actual:
   for tid,_ in actual:
    owner=u._job(tid)['org'];u.accept(owner,'c',tid,now);u.close(owner,'r',tid,'synthetic completion',now);metrics['closed_jobs']+=1
   now+=1;actual=u.offer('c',now)
  assert all(not [j for j in u.inbox(o,'c') if j['state']!='closed'] for o in ('maintenance','public_safety'))
 assert k.verify();metrics.update(seed=seed,audit_events=k.db.execute('SELECT count(*) FROM events').fetchone()[0],ledger_verified=True,seconds=round(time.perf_counter()-started,3),synthetic=True);return metrics
if __name__=='__main__':print(json.dumps(run(),indent=2))
