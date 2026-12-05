"""Synthetic three-window benchmark. All policy and time costs are assumptions."""
from dataclasses import replace
import json, random, time
from organization import Observation, ShareRule, learn, evaluate, pairs, handoffs

RULES=[ShareRule('gate','arrival','office','register','guest_ref',True,False,True,100),
       ShareRule('guard','issue','cashier','check','key_ref',True,True,True,100),
       ShareRule('dispatch','report','maintenance','workorder','fault_ref',True,False,True,300)]

def generate(start,n,seed,regime):
    rng=random.Random(seed); out=[]
    for i in range(start,start+n):
        for j,r in enumerate(RULES):
            at=i*1000+j*300; seq=i*6+j*2; case=f'{i}:{j}'
            a=Observation('city',case,case+':a',seq,at,r.source_unit,r.source_stage,r.field,'value:'+case,'evidence:'+case)
            b=replace(a,event=case+':b',seq=seq+1,at=at+(rng.randint(10,50) if j==0 else rng.randint(70,95) if j==1 else rng.randint(100,250)),unit=r.target_unit,stage=r.target_stage,seconds=rng.randint(20,60))
            if j!=1:
                x=rng.random(); p={'stable':.01,'drift':.40,'mixed':.20}[regime]
                if x<p/2: b=replace(b,value='changed:'+case)
                elif x<p: b=replace(b,source='other:'+case)
            out.extend((a,b))
    return out

def run():
    results=[]; t=time.perf_counter()
    for seed in range(10):
        for regime in ('stable','validation_drift','test_drift'):
            tr=generate(0,100,seed,'stable'); va=generate(100,100,seed+100,'drift' if regime=='validation_drift' else 'stable'); te=generate(200,100,seed+200,'mixed' if regime=='test_drift' else 'stable')
            report=learn(tr+va,'city',RULES,cutoff=99999,validation_end=199999,min_cases=50,min_rate=.95)
            ev=evaluate(te,'city',RULES,report)
            check=[r for r in pairs(te,'city',RULES) if r['reason']=='independent_required']
            results.append(dict(seed=seed,regime=regime,review=sum(p['status']=='review' for p in report['proposals']),abstain=sum(p['status']=='abstain' for p in report['proposals']),independent_checks_retained=len(check),**ev))
    summary={}
    for regime in ('stable','validation_drift','test_drift'):
        g=[r for r in results if r['regime']==regime]
        summary[regime]={k:sum(r[k] for r in g) for k in ('review','abstain','independent_checks_retained','targets','potential_prefills','retained','potential_seconds')}
    data=dict(trials=len(results),synthetic_cases=len(results)*900,observations=len(results)*1800,summary=summary,example_handoffs=handoffs(generate(200,100,200,'stable'),'city'),seconds=time.perf_counter()-t,results=results)
    print(json.dumps({k:v for k,v in data.items() if k!='results'},indent=2)); open('benchmark_org.json','w').write(json.dumps(data,indent=2))
if __name__=='__main__': run()
