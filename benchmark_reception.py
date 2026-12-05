"""Synthetic reception shift cycles; no real visitor or staff data."""
import json,time
from citizen import Rejected
from nyirbator_security import demo
from work import Work

def run(n=30):
    start=time.perf_counter();k,u,s,_=demo();r=s.reception;w=Work(u);o='security_provider';site='demo-facility';asset='demo-key';guard='g1';base=1439
    wid=w.watch(o,'c','Ellenőrizd a portaszolgálatot',1,base)
    results={'cycles':n,'arrivals':0,'departures':0,'confirmed_key_transfers':0,'confirmed_handovers':0,'overdue_visits':0,'overdue_keys':0,'overdue_handovers':0,'duplicate_requests_without_new_event':0,'blocked_missing_key_issues':0,'resolved_key_exceptions':0,'dot_reports':0,'empty_final_states':0,'llm_calls':0}
    for i in range(n):
        t=base+20*i;v=f'v{i}';req=f'arrival{i}';r.arrive(o,guard,site,req,v,'synthetic-ref',t+5,t);results['arrivals']+=1
        anchor=k.anchor();r.arrive(o,guard,site,req,v,'synthetic-ref',t+5,t);assert anchor==k.anchor();results['duplicate_requests_without_new_event']+=1
        p=s.propose(o,guard,site,asset,'holder','issue',t+1);s.confirm(o,'holder',p,t+2);results['confirmed_key_transfers']+=1
        rev=s._asset(o,site,asset)['rev'];r.key_due(o,guard,site,f'due{i}',asset,rev,t+5,t+3);r.shift_due(o,'c',site,f'shift{i}',s._shift(o,site)['rev'],t+5,t+3)
        reports=w.tick(t+6);assert len(reports)==1;d=reports[0][1]['data']['reception'];results['dot_reports']+=1
        assert d['open_visits'][0]['overdue'] and d['keys'][0]['overdue'] and d['handover_overdue'];results['overdue_visits']+=1;results['overdue_keys']+=1;results['overdue_handovers']+=1
        assert w.tick(t+6)==[]
        r.missing(o,guard,site,f'missing{i}',asset,'synthetic-missing',t+7)
        p=s.propose(o,guard,site,asset,'holder','return',t+8);s.confirm(o,'holder',p,t+9);results['confirmed_key_transfers']+=1
        try:s.propose(o,guard,site,asset,'holder','issue',t+9)
        except Rejected:results['blocked_missing_key_issues']+=1
        else:raise AssertionError('missing key issued')
        r.resolve_key(o,'r',site,f'found{i}',asset,'synthetic-found',t+10);results['resolved_key_exceptions']+=1
        other='g2' if guard=='g1' else 'g1';h=s.propose_handover(o,guard,other,site,t+11);s.confirm_handover(o,other,h,t+12);guard=other;results['confirmed_handovers']+=1
        r.depart(o,guard,site,f'depart{i}',v,t+13);results['departures']+=1
        d=w.tick(t+14)[0][1]['data']['reception'];results['dot_reports']+=1;assert not d['open_visits'] and not d['keys'][0]['holder_recorded'] and not d['keys'][0]['missing_reported'] and d['handover_due'] is None;results['empty_final_states']+=1
    w.stop(o,'c',wid,base+20*n);assert not w.tick(base+20*n+1);results['audit_events']=k.anchor()[0];results['chain_valid']=k.verify();results['seconds']=round(time.perf_counter()-start,4);k.db.close();return results
if __name__=='__main__':print(json.dumps(run(),indent=2))
