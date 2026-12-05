"""Read-only budget sensitivity over the configured site portfolio, not a city budget.
Historical monthly cost is a reference, never a service floor. All transfers hypothetical.
"""
from citizen import Rejected,digest
from analyst import month,require
from city_capacity import scope as city_scope

RATES=(0,5,10,20)
METRICS=('operating_budget','operating_cost')

def scope(w,actor):
    orgs=set(city_scope(w.u,actor))|{o for o,s in w.sites.sites}
    guard=getattr(w.u,'city_scope_guard',None)
    if guard:guard(actor,orgs)
    for o in sorted(orgs):w.u._role(o,actor,{'director'})
    require(w.sites.sites,'no configured site portfolio')
    return [[o,s] for o,s in sorted(w.sites.sites)]

def scenario(rows,pct):
    # Compare independent proportional cuts with an unrestricted, pooled counterfactual.
    # Greedy transfers of surplus to deficit attain the exact aggregate lower bound.
    require(type(pct) is int and 0<=pct<=100,'invalid cut')
    a=[{'org':r['org'],'site':r['site'],'cost_huf':r['cost_huf'],
        'baseline_budget_huf':r['budget_huf'],'uniform_budget_huf':r['budget_huf']*(100-pct)//100} for r in rows]
    for x in a:x['pooled_budget_huf']=x['uniform_budget_huf']
    donors=[x for x in a if x['uniform_budget_huf']>x['cost_huf']]
    recipients=[x for x in a if x['uniform_budget_huf']<x['cost_huf']]
    transfers=[];i=0
    for dest in recipients:
        while i<len(donors) and dest['pooled_budget_huf']<dest['cost_huf']:
            src=donors[i];n=min(src['pooled_budget_huf']-src['cost_huf'],dest['cost_huf']-dest['pooled_budget_huf'])
            if n:
                src['pooled_budget_huf']-=n;dest['pooled_budget_huf']+=n
                transfers.append({'from':[src['org'],src['site']],'to':[dest['org'],dest['site']],'huf':n})
            if src['pooled_budget_huf']==src['cost_huf']:i+=1
    for x in a:
        x['uniform_gap_huf']=max(0,x['cost_huf']-x['uniform_budget_huf']);x['pooled_gap_huf']=max(0,x['cost_huf']-x['pooled_budget_huf'])
    total=sum(x['uniform_budget_huf'] for x in a);cost=sum(x['cost_huf'] for x in a)
    uniform=sum(x['uniform_gap_huf'] for x in a);pooled=sum(x['pooled_gap_huf'] for x in a)
    require(sum(x['pooled_budget_huf'] for x in a)==total and pooled==max(0,cost-total) and sum(t['huf'] for t in transfers)==uniform-pooled,'scenario arithmetic integrity')
    return {'cut_pct':pct,'total_budget_huf':total,'historical_cost_huf':cost,'uniform_gap_huf':uniform,'pooled_gap_huf':pooled,'hypothetical_reallocation_huf':uniform-pooled,'sites':a,'transfers':transfers,'pooled_gap_is_lower_bound':True}

def report(w,actor,period,now):
    month(period);w.u._time(now);portfolio=scope(w,actor);require(w.k.verify(),'city ledger integrity')
    rows=[];gaps=[]
    for org,site in portfolio:
        s=w.sites.snapshot(org,actor,site,period,now);f=s['facts']
        missing=[m for m in METRICS if m not in f];conflicts=[m for m in METRICS if m in s['conflicts']]
        if missing or conflicts:
            gaps.append({'org':org,'site':site,'missing':missing,'conflicts':conflicts});continue
        rows.append({'org':org,'site':site,'name':w.sites.sites[(org,site)],'budget_huf':f['operating_budget']['value'],'cost_huf':f['operating_cost']['value'],'evidence':{m:f[m] for m in METRICS}})
    return {'period':period,'as_of':now,'portfolio':portfolio,'coverage':{'complete_sites':len(rows),'configured_sites':len(portfolio)},'inputs':rows,'gaps':gaps,
        'scenarios':[] if gaps else [scenario(rows,pct) for pct in RATES],
        'scope':'configured_site_portfolio_not_whole_city','input_status':'unverified_import','disjoint_costs_and_budgets_verified':False,
        'service_quality_proven':False,'transfer_authorized':False,'savings_proven':False,'action_authorized':False,
        'limitations':['Assumes comparable monthly operating budgets and costs, without duplicated shared costs. This is not verified.','Historical cost is not a forecast or a minimum service requirement.','Pooled case assumes unrestricted transfers, without legal, contract, earmarking or cash constraints.','No transfer, cost reduction, payment or operational change is authorized.','No totals or simulations when any configured site lacks unambiguous budget and cost evidence.','Rounding: each reduced site budget is rounded down to whole HUF.']}
