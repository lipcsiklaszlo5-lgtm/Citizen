"""Experimental model compiler: untrusted structured claims -> reviewed declarative model.
No natural-language parser, identity service, or production authorization is implemented.
"""
from collections import defaultdict, deque
from copy import deepcopy
from citizen import digest, canonical, compile_model, Rejected

SCHEMA = {'type': {'states','initial','terminal'}, 'action': {'type','from','to','roles','required','custody'}, 'rule': {'type','state','after_seconds','action'}}
MANDATORY = {'type': {'states','initial','terminal'}, 'action': {'type','from','to','roles','required','custody'}, 'rule': SCHEMA['rule']}

def check_model(spec, metadata):
    """Finite abstraction: state + presence of holder. Checks all reachable states.
    Not a proof of multi-object, distributed or temporal behavior.
    """
    errors=[]; total=0
    for typ, states in spec['types'].items():
        start=metadata[typ]['initial']; terminal=metadata[typ]['terminal']
        if start not in states or not set(terminal)<=set(states):
            errors.append(f'{typ}: invalid initial/terminal'); continue
        actions={n:a for n,a in spec['actions'].items() if a['type']==typ}
        seen={(start,False)}; queue=deque(seen)
        while queue:
            state,held=queue.popleft(); total+=1; nexts=[]
            for name,a in actions.items():
                if state not in a['from']: continue
                if a.get('custody')=='take' and held:
                    errors.append(f'{typ}.{name}: double custody reachable'); continue
                if a.get('custody')=='return' and not held:
                    errors.append(f'{typ}.{name}: return without custody reachable'); continue
                h= True if a.get('custody')=='take' else False if a.get('custody')=='return' else held
                dest=(a['to'],h); nexts.append(dest)
                if dest not in seen: seen.add(dest); queue.append(dest)
            if not nexts and state not in terminal: errors.append(f'{typ}.{state}: nonterminal dead end')
            if state in terminal and held: errors.append(f'{typ}.{state}: terminal retains custody')
        for state in set(states)-{s for s,h in seen}: errors.append(f'{typ}.{state}: unreachable state')
        # Reject any automation cycle in the state graph, regardless of timeout.
        graph=defaultdict(set)
        for r in spec['rules']:
            if r['type']==typ: graph[r['state']].add(spec['actions'][r['action']]['to'])
        def visit(n,path):
            if n in path: return True
            return any(visit(v,path|{n}) for v in graph[n])
        if any(visit(n,set()) for n in list(graph)): errors.append(f'{typ}: automation cycle')
    return {'errors':sorted(set(errors)), 'reachable_abstract_states':total}

def propose(name,version,claims,approved_sources):
    """Claims from an adapter are untrusted; only independently reviewed source/claim
    digests can be eligible. A source ID by itself confers no authority.
    approved_sources is supplied by a trusted reviewer, never the adapter.
    """
    groups=defaultdict(dict); unknown=[]; errors=[]; provenance={}
    for c in claims:
        if not isinstance(c,dict) or set(c)!={'kind','id','field','value','source'}: errors.append('invalid claim envelope'); continue
        kind,ident,field=c['kind'],c['id'],c['field']
        if not all(isinstance(x,str) and x for x in (kind,ident,field,c['source'])) or kind not in SCHEMA or field not in SCHEMA[kind]: errors.append('unknown claim field'); continue
        if digest(c) not in approved_sources: unknown.append(f'{kind}.{ident}.{field}: unreviewed'); continue
        key=(kind,ident); groups[key].setdefault(field,{}).setdefault(canonical(c['value']),[]).append(c['source'])
    records=defaultdict(dict)
    for (kind,ident),fields in sorted(groups.items()):
        for missing in MANDATORY[kind]-fields.keys(): unknown.append(f'{kind}.{ident}.{missing}: missing')
        record={}
        for field,values in fields.items():
            if len(values)!=1: errors.append(f'{kind}.{ident}.{field}: conflicting claims'); continue
            val,src=next(iter(values.items())); import json
            record[field]=json.loads(val); provenance[f'{kind}.{ident}.{field}']=sorted(set(src))
        records[kind][ident]=record
    result={'spec':None,'metadata':None,'unknown':sorted(set(unknown)),'errors':sorted(set(errors)),'provenance':provenance,'verification':None}
    if unknown or errors: return result
    try:
        for typ,r in records['type'].items():
            if not isinstance(r['states'],list) or not all(isinstance(v,str) and v for v in r['states']) or not isinstance(r['initial'],str) or not isinstance(r['terminal'],list) or not all(isinstance(v,str) for v in r['terminal']): raise Rejected('invalid type fields')
        for a in records['action'].values():
            if not all(isinstance(a[k],str) and a[k] for k in ('type','to')) or not all(isinstance(a[k],list) and all(isinstance(v,str) and v for v in a[k]) for k in ('from','roles','required')): raise Rejected('invalid action fields')
            if 'system' in a['roles'] and a['roles']!=['system']: raise Rejected('mixed human/system role')
        for r in records['rule'].values():
            if type(r['after_seconds']) is not int or r['after_seconds']<=0: raise Rejected('invalid timer')
        spec=compile_model({'name':name,'version':version,'types':{k:v['states'] for k,v in records['type'].items()},'actions':records['action'],'rules':list(records['rule'].values())})
        report=check_model(spec,records['type']); result['verification']=report
        if report['errors']: result['errors']=report['errors']; return result
        result['spec']=spec; result['metadata']=records['type']; return result
    except (Rejected,TypeError,KeyError,ValueError,AttributeError) as e: result['errors']=[str(e)]; return result

def approve_and_install(kernel,org,candidate,reviewed_digest):
    """Caller is trusted admin. Digest represents explicit approval, NOT authentication."""
    if candidate['errors'] or candidate['unknown'] or candidate['spec'] is None or digest(candidate)!=reviewed_digest: raise Rejected('not approved')
    verified=check_model(compile_model(candidate['spec']),candidate['metadata'])
    if verified['errors']: raise Rejected('verification failed')
    kernel.install(org,candidate['spec'])

def claims_from_records(records,source):
    """Example adapter contract. This is structured input, not NL understanding."""
    return [{'kind':kind,'id':ident,'field':field,'value':value,'source':source} for kind,items in records.items() for ident,record in items.items() for field,value in record.items()]

def assess_upgrade(kernel,org,candidate):
    """Report semantic changes and test historic transitions against proposed rules.
    Counterfactual review only; never edits history or authorizes changes.
    """
    new=candidate['spec']; old=kernel.model(org)
    if not new or candidate['unknown'] or candidate['errors']: raise Rejected('invalid upgrade candidate')
    if new['version']!=old['version']+1: raise Rejected('nonsequential upgrade')
    added=[]; removed=[]; modified=[]; grants=[]
    for name in sorted(set(old['actions'])|set(new['actions'])):
        a=old['actions'].get(name); b=new['actions'].get(name)
        if a is None: added.append(name)
        elif b is None: removed.append(name)
        elif a!=b: modified.append(name)
        if b:
            for role in sorted(set(b['roles'])-set((a or {}).get('roles',[]))): grants.append([name,role])
    import json
    historical=0; mismatches=[]
    for row in kernel.db.execute('SELECT seq,body FROM events WHERE org=? ORDER BY seq',(org,)):
        body=json.loads(row['body'])
        for c in body.get('changes',[]):
            historical+=1; a=new['actions'].get(c['action']); reasons=[]
            if not a: reasons.append('removed action')
            else:
                if a['type']!=c['type'] or c['before'] not in a['from'] or c['after']!=a['to']: reasons.append('changed transition')
                if kernel._actor(org,body['actor']) not in a['roles']: reasons.append('changed permission')
                if any(not isinstance(c['params'].get(k),str) or not c['params'][k].strip() for k in a.get('required',[])): reasons.append('new required field')
                custody='take' if c['holder_before'] is None and c['holder_after'] is not None else 'return' if c['holder_before'] is not None and c['holder_after'] is None else None
                if custody!=a.get('custody'): reasons.append('changed custody')
            if reasons: mismatches.append({'seq':row['seq'],'action':c['action'],'reasons':reasons})
    live=[]
    for o in kernel.db.execute('SELECT id,type,state,holder FROM objects WHERE org=? ORDER BY id',(org,)):
        if o['state'] not in new['types'].get(o['type'],[]): live.append({'id':o['id'],'reason':'migration required'})
        elif o['holder'] is not None and not any(a['type']==o['type'] and o['state'] in a['from'] and a.get('custody')=='return' for a in new['actions'].values()): live.append({'id':o['id'],'reason':'live holder has no direct return'})
    return {'added':added,'removed':removed,'modified':modified,'new_grants':grants,'rules_changed':old['rules']!=new['rules'],'historic_operations':historical,'counterfactual_mismatches':mismatches,'live_blockers':live,'old_hash':digest(old),'new_hash':digest(new),'anchor':list(kernel.anchor())}

def approve_upgrade(kernel,org,candidate,reviewed_digest,reviewed_report_digest):
    """Single-process prototype: re-evaluate report immediately before installation.
    Not a concurrency-safe production migration protocol.
    """
    report=assess_upgrade(kernel,org,candidate)
    if report['live_blockers'] or digest(report)!=reviewed_report_digest: raise Rejected('upgrade report changed or live blocker')
    approve_and_install(kernel,org,candidate,reviewed_digest)
