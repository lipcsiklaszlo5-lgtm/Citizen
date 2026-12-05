"""Read-only cross-institution workload and shared-resource advisory.
Never assigns work, estimates savings, or infers staff availability from a free queue slot.
"""
from citizen import Rejected,digest
from collections import Counter

COMMAND='mutasd a városi kapacitásokat'
ALIASES={COMMAND,'vizsgáld meg a város közös erőforrásait','mutasd a városi feladatok torlódásait'}

def scope(u,actor):
    if getattr(u,'city_scope_blocked',False):raise Rejected('explicit cross-organization identity required')
    orgs={u.center}
    for (src,_),(dst,*_) in u.routes.items():orgs.update((src,dst))
    for owner,_,allowed in u.resources.values():orgs.add(owner);orgs.update(allowed)
    guard=getattr(u,'city_scope_guard',None)
    if guard:guard(actor,orgs)
    for org in sorted(orgs):u._role(org,actor,{'director'})
    return sorted(orgs)

def report(u,actor,now):
    u._time(now);orgs=scope(u,actor)
    if not u.k.verify():raise Rejected('city ledger integrity')
    # This is a live queue view, not a reconstruction of past states.
    jobs=[dict(r) for r in u.db.execute('SELECT * FROM urban_jobs ORDER BY priority DESC,due,created,id')]
    if any(j['org'] not in orgs or j['changed']>now or j['created']>now for j in jobs):raise Rejected('city queue scope/time mismatch')
    open_jobs=[j for j in jobs if j['state'] not in ('closed','withdrawn')]
    busy={j['resource']:j['id'] for j in open_jobs if j['state'] in ('offered','active')}
    if None in busy or not set(busy)<=set(u.resources):raise Rejected('invalid resource occupancy')
    counts=Counter();items=[]
    for j in open_jobs:
        d=u.detail(j['org'],actor,j['id'])
        compatible=sorted(r for r,(_,skills,allowed) in u.resources.items() if j['skill'] in skills and j['org'] in allowed)
        dependencies=[r[0] for r in u.db.execute("SELECT p.id FROM urban_dependencies d JOIN urban_jobs p ON p.id=d.requires WHERE d.job=? AND p.state!='closed' ORDER BY p.id",(j['id'],))]
        if j['state'] in ('active','offered'):reason=j['state']
        elif j['state']!='queued':raise Rejected('invalid queue state')
        elif not u._source_current(j):reason='stale_source'
        elif dependencies:reason='dependency'
        elif not compatible:reason='no_compatible_resource'
        elif all(r in busy for r in compatible):reason='resource_busy'
        else:reason='candidate'
        counts[reason]+=1
        items.append({**d,'org':j['org'],'overdue':j['due']<now,'reason':reason,'compatible_resources':compatible,'dependencies':dependencies})
    # Advisory one-slot allocation: prioritize existing policy, no changes to queue.
    reserved=set(busy);candidates=[]
    for j in items:
        if j['reason']!='candidate':continue
        options=[r for r in j['compatible_resources'] if r not in reserved]
        if not options:j['reason']='competing_candidate';counts['candidate']-=1;counts['competing_candidate']+=1;continue
        r=min(options,key=lambda x:(len(u.resources[x][2]),len(u.resources[x][1]),x))
        reserved.add(r);candidates.append({'job':j['id'],'resource':r,'org':j['org'],'site':j['site']})
    return {'scope':orgs,'as_of':now,'open_count':len(items),'overdue_count':sum(j['overdue'] for j in items),'reason_counts':dict(sorted((k,v) for k,v in counts.items() if v)),'jobs':items,'resources':[{'id':r,'owner':owner,'allowed_orgs':sorted(allowed),'queue_occupied':r in busy} for r,(owner,skills,allowed) in sorted(u.resources.items())],'candidate_offers':candidates,'action_authorized':False,'physical_availability_verified':False,'savings_proven':False,'limitations':['Queue occupancy is not physical staff availability or working time.','Candidate offers are advisory; no route, travel, shift, cost or service-quality optimization.','Hidden site names remain hidden.','Current queue only; no historical reconstruction.']}
