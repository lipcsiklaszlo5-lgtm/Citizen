"""Read-only operational learning: version-bound, time-separated SLA alert calibration.
Trusted local analyst API, not an authorization boundary. No LLM or network.
"""
from collections import Counter
import json, math
from citizen import digest, Rejected


def episodes(kernel, org, typ, state, as_of):
    """Reconstruct dwell episodes from scoped, integrity-checked event history.
    All state-changing events must be chronological per object. A same-state action
    resets the dwell clock, matching the V0.2 kernel. Excludes old-model episodes.
    """
    if not kernel.verify(): raise Rejected('invalid audit chain')
    version=kernel.model(org)['version']; opened={}; out=[]; active_version=None
    for row in kernel.db.execute('SELECT body FROM events WHERE org=? ORDER BY seq',(org,)):
        b=json.loads(row['body']); kind=b['kind']
        if kind=='model':
            active_version=b['version']; opened.clear(); continue
        if kind=='seed': changes=[dict(id=b['id'],type=b['type'],after=b['state'],before=None)]
        elif kind=='operations': changes=b['changes']
        else: continue
        t=b['at']
        if active_version!=version or t>as_of: continue
        for c in changes:
            if c['type']!=typ: continue
            ident=c['id']; old=opened.pop(ident,None)
            if old is not None:
                if c['before']!=state or t<old: raise Rejected('inconsistent episode')
                out.append((ident,old,t))
            if c['after']==state: opened[ident]=t
    out.extend((ident,start,None) for ident,start in opened.items())
    return sorted(out,key=lambda v:(v[1],v[0]))


def cohort(ep, lo, hi, deadline):
    # Only episodes whose entire deadline is observable inside their time window.
    # Ongoing at deadline = breach; no need to wait for completion.
    return [(start, min(end-start, deadline+1) if end is not None and end<=start+deadline else deadline+1)
            for _,start,end in ep if lo<=start and start+deadline<=hi]


def score(rows, threshold, deadline, false_cost=1, missed_cost=10, lead_value=1):
    tp=fp=fn=tn=0
    for _,duration in rows:
        late=duration>deadline; alerted=duration>threshold
        if late and alerted: tp+=1
        elif late: fn+=1
        elif alerted: fp+=1
        else: tn+=1
    lead=deadline-threshold
    # Cost units set by reviewer, not real currency or measured savings.
    loss=fp*false_cost+fn*missed_cost-tp*lead_value*lead/deadline
    return dict(n=len(rows),tp=tp,fp=fp,fn=fn,tn=tn,lead_seconds=lead,loss=round(loss,8))


def propose_monitor(kernel,org,typ,state,*,cutoff,as_of,deadline,baseline,min_lead,min_samples=50,min_breaches=5, false_cost=1,lead_value=1,max_false_rate=0.25):
    if not all(type(v) is int for v in (cutoff,as_of,deadline,baseline,min_lead,min_samples,min_breaches)) or not (0<min_lead<deadline and 0<baseline<=deadline-min_lead and as_of>cutoff and min_samples>0 and min_breaches>0 and false_cost>0 and lead_value>=0 and 0<=max_false_rate<=1 and all(math.isfinite(x) for x in (false_cost,lead_value,max_false_rate))): raise Rejected('invalid reviewed policy')
    model=kernel.model(org)
    if state not in model['types'].get(typ,[]): raise Rejected('unknown state')
    ep=episodes(kernel,org,typ,state,as_of)
    train=cohort(ep,-10**30,cutoff,deadline); hold=cohort(ep,cutoff+1,as_of,deadline)
    policy=dict(deadline=deadline,baseline=baseline,min_lead=min_lead,min_samples=min_samples,min_breaches=min_breaches,false_cost=false_cost,lead_value=lead_value,max_false_rate=max_false_rate)
    report=dict(org=org,type=typ,state=state,model_hash=digest(model),anchor=list(kernel.anchor()),cutoff=cutoff,as_of=as_of,policy=policy,train_n=len(train),holdout_n=len(hold),threshold=None,status='abstain',reason=None)
    if min(len(train),len(hold))<min_samples or min(sum(d>deadline for _,d in train),sum(d>deadline for _,d in hold))<min_breaches:
        report['reason']='insufficient mature episodes or breaches'; return report
    # Optimize on train only: all relevant breakpoints + fixed baseline.
    thresholds={1,baseline,deadline-min_lead}|{d for _,d in train if 1<=d<=deadline-min_lead}
    f=lambda rows,t: score(rows,t,deadline,false_cost=false_cost,lead_value=lead_value)
    best=min(thresholds,key=lambda t:(f(train,t)['loss'],t))
    report.update(threshold=best,train_baseline=f(train,baseline),train_candidate=f(train,best),holdout_baseline=f(hold,baseline),holdout_candidate=f(hold,best))
    if best==baseline or report['holdout_candidate']['loss']>=report['holdout_baseline']['loss'] or report['holdout_candidate']['fn']>report['holdout_baseline']['fn']:
        report['reason']='no held-out improvement'; return report
    h=report['holdout_candidate']; negatives=h['fp']+h['tn']
    if not negatives or h['fp']/negatives>max_false_rate:
        report['reason']='held-out false alarm rate exceeds reviewed limit'; return report
    report['status']='review'; return report


def approve_monitor(kernel,report,reviewed_digest):
    """Trusted reviewer only; signed identity and persistent activation are future work."""
    if digest(report)!=reviewed_digest or report['status']!='review': raise Rejected('not reviewed')
    p=report['policy']; fresh=propose_monitor(kernel,report['org'],report['type'],report['state'],cutoff=report['cutoff'],as_of=report['as_of'],**p)
    if digest(fresh)!=reviewed_digest: raise Rejected('stale or invalid proposal')
    return {'report':json.loads(json.dumps(report)), 'approval_digest':reviewed_digest}


def advisory_alerts(kernel,approved,now,*,trusted_digest):
    """Read-only advisory, no permission change or transaction. Trusted digest must
    be stored outside untrusted adapter input. No delivery, dedup or scheduler.
    """
    r=approved['report']; org=r['org']
    if r['status']!='review' or digest(r)!=trusted_digest or approved['approval_digest']!=trusted_digest or digest(kernel.model(org))!=r['model_hash'] or not kernel.verify(): raise Rejected('invalid or stale monitor')
    seq,old_hash=r['anchor']; prefix=kernel.db.execute('SELECT hash FROM events WHERE seq=?',(seq,)).fetchone()
    if not prefix or prefix['hash']!=old_hash: raise Rejected('approved audit prefix missing')
    if now<r['as_of']: raise Rejected('invalid monitoring time')
    return [dict(id=o['id'],age=now-o['changed'],threshold=r['threshold'],kind='advisory') for o in kernel.db.execute('SELECT id,changed FROM objects WHERE org=? AND type=? AND state=? ORDER BY id',(org,r['type'],r['state'])) if now-o['changed']>=r['threshold'] and now-o['changed']<r['policy']['deadline']]


def discover_routes(kernel,org,typ):
    """Observed adjacent actions per object (current model only); no inferred authority."""
    if not kernel.verify(): raise Rejected('invalid audit chain')
    version=kernel.model(org)['version']; prev={}; pairs=Counter(); actions=Counter()
    for row in kernel.db.execute('SELECT body FROM events WHERE org=? ORDER BY seq',(org,)):
        b=json.loads(row['body'])
        if b.get('model_version')!=version: continue
        for c in b['changes']:
            if c['type']!=typ: continue
            ident=c['id']; a=c['action']; actions[a]+=1
            if ident in prev: pairs[(prev[ident],a)]+=1
            prev[ident]=a
    return {'actions':dict(sorted(actions.items())), 'pairs':[{'from':a,'to':b,'count':n} for (a,b),n in sorted(pairs.items())]}
