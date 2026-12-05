"""Read-only cross-unit process discovery over a separately normalized event feed.
Trusted analyst and policy inputs; no cross-tenant access or runtime data sharing.
Synthetic opaque value IDs, not hashes of real personal data.
"""
from collections import defaultdict, Counter
from dataclasses import dataclass
from citizen import digest, Rejected

@dataclass(frozen=True)
class Observation:
    tenant: str
    case: str
    event: str
    seq: int
    at: int
    unit: str
    stage: str
    field: str
    value: str
    source: str
    kind: str = 'capture'  # capture, verify, correction
    seconds: int = 0  # measured transcription time if known

@dataclass(frozen=True)
class ShareRule:
    source_unit: str
    source_stage: str
    target_unit: str
    target_stage: str
    field: str
    permitted: bool
    independent: bool
    authoritative: bool
    max_age: int

    @property
    def route(self):
        return (self.source_unit,self.source_stage,self.target_unit,self.target_stage,self.field)


def validate_feed(observations, tenant):
    seen=set(); seqs=set(); out=[]
    for r in observations:
        if r.tenant!=tenant: raise Rejected('cross tenant feed')
        if not all(isinstance(s,str) and s.strip() for s in (r.tenant,r.case,r.event,r.unit,r.stage,r.field,r.value,r.source)) or r.kind not in ('capture','verify','correction') or any(type(x) is not int or x<0 for x in (r.seq,r.at,r.seconds)):
            raise Rejected('invalid observation')
        if r.event in seen or r.seq in seqs: raise Rejected('duplicate identity')
        seen.add(r.event); seqs.add(r.seq); out.append(r)
    out.sort(key=lambda r:r.seq)
    if any(a.at>b.at for a,b in zip(out,out[1:])): raise Rejected('time reversal')
    return out


def policy_index(rules):
    result={}
    for r in rules:
        if r.route in result or type(r.max_age) is not int or r.max_age<0 or any(type(x) is not bool for x in (r.permitted,r.independent,r.authoritative)):
            raise Rejected('invalid or ambiguous reviewed policy')
        result[r.route]=r
    return result


def pairs(observations, tenant, rules):
    """For each target, compare latest prior observation per upstream stage.
    Count at most once per target and route. Unknown policy never authorizes reuse.
    A later correction to the same field invalidates older candidate sources.
    """
    idx=policy_index(rules); previous=defaultdict(dict); result=[]
    for b in validate_feed(observations,tenant):
        k=(b.case,b.field); history=previous[k]
        if b.kind=='correction':
            history.clear()
        for a in history.values():
            if a.unit==b.unit: continue
            route=(a.unit,a.stage,b.unit,b.stage,b.field)
            rule=idx.get(route); equal=a.value==b.value; same_source=a.source==b.source
            if b.kind!='capture' or a.kind not in ('capture','correction'): reason='verification_or_correction'
            elif rule is None: reason='unknown_policy'
            elif not rule.permitted: reason='sharing_denied'
            elif rule.independent: reason='independent_required'
            elif not rule.authoritative: reason='not_authoritative'
            elif b.at-a.at>rule.max_age: reason='stale'
            elif not equal: reason='value_conflict'
            elif not same_source: reason='different_provenance'
            else: reason='potential_prefill'
            result.append(dict(route=route,case=b.case,target=b.event,source=a.event,at=b.at,delay=b.at-a.at,seconds=b.seconds,reason=reason,equal=equal))
        history[(b.unit,b.stage)]=b
    return result


def summarize(rows):
    by=defaultdict(list)
    for r in rows: by[r['route']].append(r)
    return {k:dict(n=len(v),cases=len({r['case'] for r in v}),matches=sum(r['reason']=='potential_prefill' for r in v), reasons=dict(Counter(r['reason'] for r in v)),mean_delay=sum(r['delay'] for r in v)/len(v),potential_seconds=sum(r['seconds'] for r in v if r['reason']=='potential_prefill')) for k,v in sorted(by.items())}


def learn(observations, tenant, rules, *, cutoff, validation_end, min_cases=20, min_rate=.95):
    """Disjoint case cohorts; any case straddling a boundary is excluded.
    A review-only proposal; no runtime action, no permissions inferred from logs.
    """
    if not (type(cutoff) is int and type(validation_end) is int and cutoff<validation_end and type(min_cases) is int and min_cases>0 and .5<=min_rate<=1): raise Rejected('invalid reviewed thresholds')
    rules=list(rules); feed=validate_feed(observations,tenant); bounds=defaultdict(list)
    for r in feed: bounds[r.case].append(r.at)
    train={k for k,v in bounds.items() if max(v)<=cutoff}
    hold={k for k,v in bounds.items() if min(v)>cutoff and max(v)<=validation_end}
    tr=summarize(pairs([r for r in feed if r.case in train],tenant,rules)); va=summarize(pairs([r for r in feed if r.case in hold],tenant,rules))
    proposals=[]
    for route,a in tr.items():
        if a['cases']<min_cases or a['matches']/a['n']<min_rate: continue
        b=va.get(route); status='abstain'
        if b and b['cases']>=min_cases and b['matches']/b['n']>=min_rate:
            status='review'
        proposals.append(dict(route=route,train=a,validation=b,status=status))
    return dict(tenant=tenant,policy_digest=digest([vars(r) for r in sorted(rules,key=lambda r:r.route)]),train_cases=len(train),validation_cases=len(hold),excluded_cases=len(bounds)-len(train)-len(hold),seen_cases=sorted(bounds),validation_end=validation_end,proposals=proposals)


def evaluate(observations,tenant,rules,report):
    """Independent evaluation; callers must supply unseen cases. Count target once
    even if two upstream routes qualify. Retain all conflicts and checks.
    """
    rules=list(rules); feed=validate_feed(observations,tenant)
    seen_cases=set(report['seen_cases'])
    if any(r.case in seen_cases or r.at<=report['validation_end'] for r in feed): raise Rejected('evaluation overlap')
    if report['tenant']!=tenant or report['policy_digest']!=digest([vars(r) for r in sorted(rules,key=lambda r:r.route)]): raise Rejected('stale or foreign report')
    routes={tuple(p['route']) for p in report['proposals'] if p['status']=='review'}
    all_rows=pairs(feed,tenant,rules)
    rows=[r for r in all_rows if r['route'] in routes]
    conflicts={r['target'] for r in all_rows if not r['equal']}
    groups=defaultdict(list)
    for r in rows: groups[r['target']].append(r)
    eligible=[v for v in groups.values() if v[0]['target'] not in conflicts and all(r['reason']=='potential_prefill' for r in v)]
    return dict(targets=len(groups),potential_prefills=len(eligible),retained=len(groups)-len(eligible),potential_seconds=sum(max(r['seconds'] for r in v) for v in eligible),reasons=dict(Counter(r['reason'] for r in rows)))


def handoffs(observations,tenant):
    """Observed inter-unit delay, not causal bottleneck or active work time.
    One entry per consecutive stage transition per case; collapse repeated fields.
    """
    prev={}; durations=defaultdict(list)
    for r in validate_feed(observations,tenant):
        stage=(r.unit,r.stage); old=prev.get(r.case)
        if old is not None and old[0]==stage: continue
        if old is not None and old[0][0]!=r.unit: durations[(old[0],stage)].append(r.at-old[1])
        prev[r.case]=(stage,r.at)
    return sorted([dict(route=k,count=len(v),mean_delay=sum(v)/len(v)) for k,v in durations.items()],key=lambda x:-x['mean_delay'])
