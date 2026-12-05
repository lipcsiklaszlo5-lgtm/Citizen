"""One read-only decision dossier, no new data entry, no operational authority."""
from analyst import require,month,prior
from city_scenario import scope,report as simulation
from city_capacity import report as capacity,scope as capacity_scope
from citizen import digest

def access(w,actor):
    return {'portfolio':scope(w,actor),'organizations':capacity_scope(w.u,actor)}

def report(w,actor,period,now):
    month(period);a=access(w,actor);require(w.k.verify(),'city ledger integrity')
    sim=simulation(w,actor,period,now);cap=capacity(w.u,actor,now)
    sites=[];findings=[];contracts=[]
    def add(kind,scope,evidence,**extra):
        findings.append({'kind':kind,'scope':scope,'evidence':evidence,'review_only':True,**extra})
    for org,site in a['portfolio']:
        s=w.sites.report(org,actor,site,period,now);sites.append({'org':org,**s})
        cur=s['current'];prev=s['previous'];f=cur['facts'];q=[org,site]
        if cur['missing'] or cur['conflicts'] or prev['conflicts']:
            add('source_quality',q,{'current_missing':cur['missing'],'current_conflicts':cur['conflicts'],'previous_conflicts':prev['conflicts']})
        if s['budget_gap_huf'] is not None and s['budget_gap_huf']>0:
            add('budget_gap',q,{m:f[m] for m in ('operating_cost','operating_budget')},difference_huf=s['budget_gap_huf'])
        if s['guard_gap_minutes'] is not None and s['guard_gap_minutes']!=0:
            add('guard_coverage_difference',q,{m:f[m] for m in ('security_required','security_verified')},difference_minutes=s['guard_gap_minutes'])
        b=s['cost_bridge']
        if b is not None:add('cost_bridge',q,{'bridge':b,'current':f,'previous':prev['facts']})
    for j in cap['jobs']:
        if j['overdue'] or j['reason'] in ('dependency','resource_busy','competing_candidate','no_compatible_resource','stale_source'):
            add('operational_review',[j['org']],{'job':j['id'],'reason':j['reason'],'overdue':j['overdue']})
    # Existing contract snapshots; no invoice processing or approval.
    import json
    for org in sorted(set(a['organizations'])|{o for o,s in a['portfolio']}):
        ids=[json.loads(r[0])['id'] for r in w.db.execute('SELECT body FROM svc_contract') if json.loads(r[0])['client']==org]
        if ids:contracts.extend(w.s.e.contract_snapshot(org,actor,ids,now))
    return {'period':period,'as_of':now,'scope':a,'sites':sites,'simulation':sim,'capacity':cap,'contracts':contracts,'findings':findings,
        'evidence_complete_for_budget':not sim['gaps'],'service_quality_proven':False,'causation_proven':False,'action_authorized':False,
        'limitations':['Configured portfolio only, not whole city.','Historical period finance and current queue are distinct; proximity is not causation.','Imports unverified; contract snapshots not new reconciliations.','No automatic transfer, payment, resource assignment or sanction.','No total of site and institution figures; shared costs may overlap.']}
