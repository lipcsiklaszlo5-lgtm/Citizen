import pytest,json
from citizen import Rejected
from nyirbator_security import demo,reference,run
O='security_provider'; S='demo-facility'; A='demo-key'
@pytest.fixture
def env():return demo()

def issue(s,t=0):return s.propose(O,'g1',S,A,'holder','issue',t)

def test_public_reference():
 p=reference();assert p['metrics']['total']==236 and len(p['public_functions'])==7 and all(x['status']=='review_only' for x in p['workflow_candidates'])
def test_proposal_not_transfer(env):
 k,u,s,x=env;issue(s);assert s._asset(O,S,A)['holder'] is None

def test_confirm_issue_return(env):
 k,u,s,x=env;p=issue(s);s.confirm(O,'holder',p,1);assert s._asset(O,S,A)['holder']=='holder';p=s.propose(O,'g1',S,A,'holder','return',2);s.confirm(O,'holder',p,3);assert s._asset(O,S,A)['holder'] is None;assert k.verify()

@pytest.mark.parametrize('actor,time',[('other',1),('g1',1),('holder',31),('holder',-1)])
def test_bad_confirmation(env,actor,time):
 k,u,s,x=env;p=issue(s);a=k.anchor();pytest.raises(Rejected,s.confirm,O,actor,p,time);assert k.anchor()==a and s._asset(O,S,A)['holder'] is None

def test_double_issue(env):
 k,u,s,x=env;p=issue(s);s.confirm(O,'holder',p,1);pytest.raises(Rejected,issue,s,2)

def test_stale_proposal(env):
 k,u,s,x=env;p=issue(s);q=s.propose(O,'g1',S,A,'other','issue',1);s.confirm(O,'holder',p,2);pytest.raises(Rejected,s.confirm,O,'other',q,3)

def test_replayed_confirmation(env):
 k,u,s,x=env;p=issue(s);s.confirm(O,'holder',p,1);pytest.raises(Rejected,s.confirm,O,'holder',p,2)

def test_wrong_return(env):
 k,u,s,x=env;p=issue(s);s.confirm(O,'holder',p,1);pytest.raises(Rejected,s.propose,O,'g1',S,A,'other','return',2)

def test_cross_site(env):
 k,u,s,x=env;pytest.raises(Rejected,s.snapshot,O,'g1','other-site')

def test_cross_org(env):
 k,u,s,x=env;p=issue(s);pytest.raises(Rejected,s.confirm,'dispatch','c',p,1)

def test_handover(env):
 k,u,s,x=env;p=s.propose_handover(O,'g1','g2',S,0);assert s._shift(O,S)['holder']=='g1';s.confirm_handover(O,'g2',p,1);assert s._shift(O,S)['holder']=='g2';pytest.raises(Rejected,issue,s,2)

def test_stale_handover(env):
 k,u,s,x=env;p=s.propose_handover(O,'g1','g2',S,0);s.note(O,'g1',S,'n','handover_note','synthetic',1);pytest.raises(Rejected,s.confirm_handover,O,'g2',p,2)

def test_handover_invalidates_pending_key(env):
 k,u,s,x=env;p=issue(s);h=s.propose_handover(O,'g1','g2',S,1);s.confirm_handover(O,'g2',h,2);pytest.raises(Rejected,s.confirm,O,'holder',p,3)

def test_handover_wrong_actor(env):
 k,u,s,x=env;p=s.propose_handover(O,'g1','g2',S,0);pytest.raises(Rejected,s.confirm_handover,O,'g1',p,1)

def test_non_authorized_guard_route(env):
 k,u,s,x=env;s.note(O,'g1',S,'x','maintenance','secret',0);pytest.raises(Rejected,s.route,O,'g1',S,'x',0)

def test_route_and_minimal_data(env):
 k,u,s,x=env;s.note(O,'g1',S,'x','maintenance','secret',0);i=s.route(O,'c',S,'x',1);j=u.inbox('maintenance','c')[0];d=u.detail('maintenance','c',j['id']);assert d['site']==S and 'secret' not in json.dumps(d);assert s.route(O,'c',S,'x',2)==i;assert len(u.inbox('maintenance','c'))==1

def test_no_manual_forgery(env):
 k,u,s,x=env;pytest.raises(Rejected,u.report,O,'c','x',['security_maintenance'],S,0)

def test_no_cross_authority(env):
 k,u,s,x=env;s.note(O,'g1',S,'x','waste','synthetic',0);pytest.raises(Rejected,s.route,O,'c',S,'x',1)

def test_dependency(env):
 k,u,s,x=env;s.note('dispatch','c','demo-public','x','waste','synthetic',0);s.route('dispatch','c','demo-public','x',1);offers=u.offer('c',1);assert len(offers)==1;tid,_=offers[0];assert u._job(tid)['category']=='municipal_review';u.accept('public_safety','c',tid,1);u.close('public_safety','r',tid,'synthetic',2);assert u._job(u.offer('c',2)[0][0])['category']=='municipal_cleanup'

def test_replay_note_conflict(env):
 k,u,s,x=env;s.note(O,'g1',S,'x','maintenance','secret',0);pytest.raises(Rejected,s.note,O,'g1',S,'x','maintenance','other',0)

def test_benchmark():
 b=run(4);assert b['chain_valid'] and b['closed_tasks']==12 and b['blocked_attempts']==8 and b['remaining_jobs']==0 and b['receipts']==8
