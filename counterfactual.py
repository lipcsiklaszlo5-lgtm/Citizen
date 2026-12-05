"""Deterministic, offline what-if simulator. Inputs are reviewed assumptions, not causal estimates.
No writes to the operational ledger; no permission inferred from event data.
"""
from dataclasses import dataclass, asdict
from collections import defaultdict, Counter
from itertools import combinations
from heapq import heappush, heappop, heapify
from math import ceil
from citizen import Rejected, digest

@dataclass(frozen=True)
class Stage:
    id: str
    pool: str
    required: bool = True
    independent: bool = False
    allowed: tuple = () # explicitly reviewed alternative modes
    source: str = '' # earlier authoritative source stage for prefill
    max_age: int = 0

@dataclass(frozen=True)
class Flow:
    id: str
    stages: tuple
    deadline: int

@dataclass(frozen=True)
class Change:
    flow: str
    stage: str
    mode: str # prefill or automate, both retain the stage
    minutes: int
    daily_fee: int = 0

@dataclass(frozen=True)
class Case:
    id: str
    flow: str
    arrival: int
    times: tuple # realized manual minutes, stage order
    evidence_valid: bool = True # known at runtime, not later target values

@dataclass(frozen=True)
class Scenario:
    id: str
    cases: tuple
    capacity: tuple # (pool, workers)
    rates: tuple # (pool, HUF per busy minute)


def require(ok, msg):
    if not ok: raise Rejected(msg)


def integer(x, low=0): return type(x) is int and x>=low

def validate(flows, scenario, changes):
    fs={f.id:f for f in flows}; require(len(fs)==len(flows) and bool(fs),'duplicate/empty flow')
    cap=dict(scenario.capacity); rates=dict(scenario.rates)
    require(len(cap)==len(scenario.capacity) and len(rates)==len(scenario.rates) and cap.keys()==rates.keys() and all(integer(v,1) for v in cap.values()) and all(integer(v) for v in rates.values()),'invalid pool')
    for f in flows:
        require(integer(f.deadline,1) and bool(f.stages),'invalid workflow')
        seen=set()
        for s in f.stages:
            require(s.id not in seen and s.pool in cap and type(s.required) is bool and type(s.independent) is bool and set(s.allowed)<= {'prefill','automate'} and integer(s.max_age),'invalid stage')
            require('prefill' not in s.allowed or (s.source in seen and s.max_age>0),'missing earlier evidence source')
            seen.add(s.id)
    ids=set()
    for c in scenario.cases:
        require(c.id not in ids and c.flow in fs and integer(c.arrival) and type(c.evidence_valid) is bool,'invalid case')
        require(len(c.times)==len(fs[c.flow].stages) and all(integer(v,1) for v in c.times),'invalid service times'); ids.add(c.id)
    require(bool(ids),'empty scenario')
    idx={}
    for ch in changes:
        require(ch.flow in fs and integer(ch.minutes,1) and integer(ch.daily_fee),'invalid change')
        st=next((s for s in fs[ch.flow].stages if s.id==ch.stage),None); key=(ch.flow,ch.stage)
        require(st is not None and key not in idx,'unknown/duplicate change')
        require(not st.independent and ch.mode in st.allowed,'unapproved or independent control')
        require(ch.mode!='automate' or not st.required,'required human stage cannot be automated')
        idx[key]=ch
    return fs,cap,rates,idx


def percentile(values,p):
    return sorted(values)[max(0,ceil(p*len(values))-1)]


def simulate(flows,scenario,changes=()):
    fs,cap,rates,idx=validate(flows,scenario,changes)
    workers={k:[0]*v for k,v in cap.items()}; ready=[]; cases={c.id:c for c in scenario.cases}
    for c in scenario.cases: heappush(ready,(c.arrival,c.id,0))
    completed=defaultdict(dict); busy=Counter(); queue=Counter(); controls=Counter(); fallbacks=Counter(); applied=Counter(); elapsed=defaultdict(list); misses=Counter(); byflow=Counter()
    while ready:
        at,cid,i=heappop(ready); c=cases[cid]; f=fs[c.flow]; st=f.stages[i]; ch=idx.get((f.id,st.id)); manual=c.times[i]; duration=manual; automated=False
        if ch and ch.mode=='automate':
            # explicit approved non-human clerical step, same downstream dependency
            start=at; duration=ch.minutes; automated=True; applied[(f.id,st.id)]+=1
        else:
            available=heappop(workers[st.pool]); start=max(at,available)
            if ch and ch.mode=='prefill':
                source_end=completed[cid][st.source]
                if c.evidence_valid and 0<=start-source_end<=st.max_age:
                    duration=min(manual,ch.minutes); applied[(f.id,st.id)]+=1
                else: fallbacks[(f.id,st.id)]+=1
            heappush(workers[st.pool],start+duration); busy[st.pool]+=duration; queue[st.pool]+=start-at
        end=start+duration; completed[cid][st.id]=end
        if st.independent: controls[(f.id,st.id)]+=1
        if i+1<len(f.stages): heappush(ready,(end,cid,i+1))
        else:
            span=end-c.arrival; elapsed[f.id].append(span); misses[f.id]+=int(span>f.deadline); byflow[f.id]+=1
    cost=sum(busy[p]*rates[p] for p in cap); fee=sum(c.daily_fee for c in changes)
    def flatten(counter): return {'/'.join(k):v for k,v in sorted(counter.items())}
    return dict(scenario=scenario.id,cases=len(cases),labor_minutes=sum(busy.values()),labor_value=cost,fee=fee,modeled_cost=cost+fee,by_pool=dict(busy),queue_minutes=dict(queue),controls=flatten(controls),fallbacks=flatten(fallbacks),applied=flatten(applied),flows={k:dict(n=byflow[k],misses=misses[k],p95=percentile(v,.95),mean=sum(v)/len(v)) for k,v in sorted(elapsed.items())})


def compare(base,variant):
    require(base['flows'].keys()==variant['flows'].keys() and base['cases']==variant['cases'],'incomparable results')
    violations=[]
    if base['controls']!=variant['controls']: violations.append('control count')
    for k,b in base['flows'].items():
        v=variant['flows'][k]
        if b['n']!=v['n'] or v['misses']>b['misses']: violations.append(k+':deadline')
        if v['p95']>b['p95']: violations.append(k+':p95')
    return dict(savings=base['modeled_cost']-variant['modeled_cost'],minutes_saved=base['labor_minutes']-variant['labor_minutes'],violations=violations)


def assessment(flows,scenarios,changes):
    rows=[]
    for s in scenarios:
        b=simulate(flows,s); v=simulate(flows,s,changes); rows.append(dict(base=b,variant=v,**compare(b,v)))
    require(bool(rows),'no scenarios')
    return dict(rows=rows,worst_savings=min(r['savings'] for r in rows),eligible=all(not r['violations'] and r['savings']>0 for r in rows))


def workload_digest(s):
    return digest(dict(cases=sorted((asdict(c) for c in s.cases),key=lambda c:c['id']),capacity=sorted(s.capacity),rates=sorted(s.rates)))

def spec_digest(flows,candidates):
    return digest(dict(flows=[asdict(f) for f in flows],candidates=[asdict(c) for c in candidates]))

def search(flows,training,candidates):
    """Exhaustive small portfolio search, maximize worst-case daily modeled benefit.
    No holdout scenarios here; no automatic deployment. Refuse >12 changes.
    """
    require(0<len(candidates)<=12,'portfolio bound'); training=tuple(training); require(bool(training),'missing training')
    require(len({s.id for s in training})==len(training) and len({workload_digest(s) for s in training})==len(training),'duplicate training scenario')
    ranked=[]; rejected=[]
    for n in range(1,len(candidates)+1):
        for ids in combinations(range(len(candidates)),n):
            try: a=assessment(flows,training,tuple(candidates[i] for i in ids))
            except Rejected as e: rejected.append(dict(ids=ids,reason=str(e))); continue
            ranked.append(dict(ids=ids,worst_savings=a['worst_savings'],eligible=a['eligible']))
    valid=sorted((r for r in ranked if r['eligible']),key=lambda r:(-r['worst_savings'],len(r['ids']),r['ids']))
    return dict(selected=valid[0]['ids'] if valid else (),ranked=ranked,rejected=rejected,training_ids=tuple(s.id for s in training),training_digests=tuple(workload_digest(s) for s in training),spec=spec_digest(flows,candidates))


def validate_selection(flows,holdout,candidates,report):
    holdout=tuple(holdout); ids=tuple(s.id for s in holdout)
    require(len(set(ids))==len(ids) and not set(ids)&set(report['training_ids']),'holdout scenario overlap')
    fingerprints=[workload_digest(s) for s in holdout]
    require(bool(holdout) and len(set(fingerprints))==len(fingerprints) and not set(fingerprints)&set(report['training_digests']),'holdout workload overlap')
    require(spec_digest(flows,candidates)==report['spec'],'changed specification')
    if not report['selected']: return dict(status='abstain',assessment=None)
    a=assessment(flows,holdout,tuple(candidates[i] for i in report['selected']))
    return dict(status='review' if a['eligible'] else 'abstain',assessment=a)
