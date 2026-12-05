"""Atomic multi-key transfer and opt-in per-key access regression."""
import pytest
from citizen import Rejected
from test_key_pin import env,O,S,PIN,issue,ret

def setup(env):
    w,a,f,_,_=env;s=f.s;s.seed(O,S,'second','g1');return w,f,s,s.key_policy

def batch(f,op='key_issue',req='batch',t=10,pin=PIN,keys=None,recipient='holder',rev=0):
    x={'keys':keys if keys is not None else [{'asset':k,'revision':rev} for k in ('demo-key','second')]}
    if op=='key_issue':x['recipient']=recipient
    return f.pin_batch(O,'g1',S,req,op,x,pin,t)

def test_batch_roundtrip(env):
    w,f,s,p=setup(env);b=batch(f);assert b['result']['count']==2
    assert all(s._asset(O,S,k)['holder']=='holder' for k in ('demo-key','second'))
    r=batch(f,'key_return','return',11,rev=1);assert r['result']['count']==2
    assert all(s._asset(O,S,k)['holder'] is None for k in ('demo-key','second'));assert w.k.verify()

def test_batch_replay_order_independent(env):
    w,f,s,p=setup(env);b=batch(f);anchor=w.k.anchor();assert batch(f,t=11,pin=None,keys=[{'asset':k,'revision':0} for k in ('second','demo-key')])==b;assert w.k.anchor()==anchor
    with pytest.raises(Rejected,match='collision'):batch(f,t=11,keys=[{'asset':'demo-key','revision':0}])

@pytest.mark.parametrize('keys',[[],[{'asset':'demo-key','revision':0}]*2,[{'asset':'demo-key','revision':0},{'asset':'unknown','revision':0}],[{'asset':'demo-key','revision':0},{'asset':'second','revision':1}],[{'asset':'demo-key','revision':False}],[{'asset':str(i),'revision':0} for i in range(21)]])
def test_batch_bad_inputs(env,keys):
    w,f,s,p=setup(env);anchor=w.k.anchor()
    with pytest.raises(Rejected):batch(f,keys=keys)
    assert w.k.anchor()==anchor and s._asset(O,S,'demo-key')['rev']==0

def test_batch_bad_pin_counts_once(env):
    w,f,s,p=setup(env)
    with pytest.raises(Rejected):batch(f,pin='0000')
    assert f.db.execute('SELECT count(*) FROM key_pin_failures').fetchone()[0]==1
    assert s._asset(O,S,'demo-key')['rev']==s._asset(O,S,'second')['rev']==0

def test_batch_mixed_holders(env):
    w,f,s,p=setup(env);issue(f);f.pin_transfer(O,'g1',S,'other','key_issue',{'asset':'second','revision':0,'recipient':'other'},'6285',10)
    with pytest.raises(Rejected,match='same recipient'):batch(f,'key_return','r',11,rev=1)
    assert s._asset(O,S,'demo-key')['holder']=='holder' and s._asset(O,S,'second')['holder']=='other'

def test_batch_rollback_midway(env,monkeypatch):
    w,f,s,p=setup(env);anchor=w.k.anchor();original=s.confirm;calls=[]
    def fail(*args):
        calls.append(1)
        if len(calls)==2:raise RuntimeError('second transfer failure')
        return original(*args)
    monkeypatch.setattr(s,'confirm',fail)
    with pytest.raises(RuntimeError):batch(f)
    assert w.k.anchor()==anchor and f.db.execute('SELECT count(*) FROM frontline_receipts').fetchone()[0]==0
    assert all(s._asset(O,S,k)['rev']==0 for k in ('demo-key','second'))

def test_policy_default_deny_and_batch_atomic(env):
    w,f,s,p=setup(env);p.enable(O,S,5);p.grant(O,S,'demo-key','holder',6)
    assert f.state(O,'g1',S,10)['key_recipients']=={'demo-key':['holder'],'second':[]}
    anchor=w.k.anchor()
    with pytest.raises(Rejected,match='permission'):batch(f)
    assert w.k.anchor()==anchor and s._asset(O,S,'demo-key')['rev']==0
    p.grant(O,S,'second','holder',10);batch(f,t=11)

def test_policy_expiry_return_allowed(env):
    w,f,s,p=setup(env);p.enable(O,S,5);p.grant(O,S,'demo-key','holder',6,11);issue(f,t=10)
    ret(f,t=11)
    with pytest.raises(Rejected,match='permission'):issue(f,req='new',revision=2,t=12)

def test_policy_fallback_proposal_confirmation(env):
    w,f,s,p=setup(env);p.enable(O,S,5)
    with pytest.raises(Rejected,match='permission'):f.record(O,'g1',S,'old','key_issue',{'asset':'demo-key','recipient':'holder'},10)
    p.grant(O,S,'demo-key','holder',10,12)
    b=f.record(O,'g1',S,'old','key_issue',{'asset':'demo-key','recipient':'holder'},10)
    pid=b['result']['proposal']
    with pytest.raises(Rejected,match='permission'):f.record(O,'holder',S,'confirm','key_confirm',{'proposal':pid},12)
    assert s._asset(O,S,'demo-key')['holder'] is None

def test_policy_revocation_and_restart(env):
    from work_demo import open_demo
    from frontline import Frontline
    from local_auth import LocalAuth
    w,f,s,p=setup(env);p.enable(O,S,5);p.grant(O,S,'demo-key','holder',6);p.revoke(O,S,'demo-key','holder',8)
    w2=open_demo(env[4]);f2=Frontline(w2,LocalAuth(w2,wall=lambda:1000))
    try:
        with pytest.raises(Rejected,match='permission'):issue(f2,t=10)
        assert w2.k.verify()
    finally:w2.db.close()

def test_policy_invalid_scope_and_time(env):
    w,f,s,p=setup(env);p.enable(O,S,5)
    for args in [(O,S,'unknown','holder',6),(O,S,'demo-key','g1',6),(O,S,'demo-key','holder',4),(O,'wrong','demo-key','holder',6),(O,S,'demo-key','holder',6,6)]:
        with pytest.raises(Rejected):p.grant(*args)

def test_policy_future_clock_rejected(env):
    w,f,s,p=setup(env);p.enable(O,S,5);p.grant(O,S,'demo-key','holder',15)
    with pytest.raises(Rejected,match='clock'):issue(f,t=10)
