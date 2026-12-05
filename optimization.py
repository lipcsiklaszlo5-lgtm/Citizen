"""CPU-only rolling-horizon advisory scheduler. No future arrivals or actual durations."""
POLICIES=('priority','deadline','slack','weighted','aging','rescue')
def plan(jobs,resources,occupied,dependencies,estimates,now):
    jobs={j['id']:j for j in jobs}
    durations={t:estimates[j['category']] for t,j in jobs.items()}
    compatible={t:tuple(sorted(r for r,(_,skills,allowed) in resources.items() if j['skill'] in skills and j['org'] in allowed)) for t,j in jobs.items()}
    busyjobs={v[0] for v in occupied.values()}
    eligible={t for t in jobs if compatible[t]}
    while True:
        bad={t for t in eligible if not set(dependencies.get(t,()))<=eligible|busyjobs}
        if not bad:break
        eligible-=bad
    due={t:jobs[t]['due'] for t in eligible}
    for _ in range(len(eligible)):
        changed=False
        for t in sorted(eligible):
            for p in dependencies.get(t,()):
                if p in due and due[p]>due[t]-durations[t]:due[p]=due[t]-durations[t];changed=True
        if not changed:break
    def rollout(policy):
        remaining=set(eligible); end={v[0]:v[1] for v in occupied.values()}; free={r:occupied.get(r,('',now))[1] for r in resources}; starts={}; first=[]; clock=now
        def rank(t):
            j=jobs[t]; p=j['priority']; d=due[t]; age=clock-j['created']; slack=d-clock-durations[t]
            key={'priority':(-p,d),'deadline':(d,-p),'slack':(slack,-p),'weighted':(slack/max(1,p) if slack>=0 else slack*p,-p),'aging':(d-2*age-10*(p-1),-p),'rescue':(slack<0, d if slack>=0 else -p, -p)}[policy]
            return (*key,j['created'],t)
        while remaining:
            ready=[t for t in remaining if all(p in end and end[p]<=clock for p in dependencies.get(t,())) and any(free[r]<=clock for r in compatible[t])]
            for t in sorted(ready,key=rank):
                choices=[r for r in compatible[t] if free[r]<=clock]
                if not choices:continue
                r=min(choices,key=lambda r:(len(resources[r][2]),len(resources[r][1]),r)); starts[t]=clock;end[t]=clock+durations[t];free[r]=end[t];remaining.remove(t)
                if clock==now:first.append((t,r))
            if not remaining:break
            future=[x for x in free.values() if x>clock]
            if not future:break
            clock=min(future)
        late=urgent=weighted_late=tardiness=max_wait=0
        for t in eligible:
            j=jobs[t]; completion=end.get(t,10**9); delay=max(0,completion-j['due']); w=3 if j['priority']>=4 else 1
            late+=bool(delay);urgent+=bool(delay) and w==3;weighted_late+=w*bool(delay);tardiness+=w*delay;max_wait=max(max_wait,starts.get(t,10**9)-j['created'])
        return (weighted_late,tardiness,max_wait,urgent,late),first
    results={p:rollout(p) for p in POLICIES}
    # Preserve the priority rollout's estimated urgent deadline performance.
    allowed=[p for p in POLICIES if results[p][0][3]<=results['priority'][0][3]]
    winner=min(allowed,key=lambda p:results[p][0]);score,offers=results[winner]
    return offers,{'policy':winner,'predicted_weighted_late':score[0],'predicted_weighted_tardiness':score[1],'predicted_max_wait':score[2],'priority_predicted_urgent_late':results['priority'][0][3],'predicted_urgent_late':score[3],'eligible':len(eligible),'blocked':len(jobs)-len(eligible)}
