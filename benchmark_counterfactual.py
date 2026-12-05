from counterfactual import *
import random, json, time

FLOWS=(Flow('camping',(Stage('arrival','gate'),Stage('register','office',allowed=('prefill',),source='arrival',max_age=180)),120),
       Flow('maintenance',(Stage('report','dispatch'),Stage('transcribe','office',required=False,allowed=('automate',)),Stage('repair','maintenance')),240),
       Flow('keys',(Stage('issue','gate'),Stage('confirm','office',independent=True)),45),
       Flow('reporting',(Stage('collect','office',required=False,allowed=('automate',)),Stage('review','office',independent=True)),180))
CANDIDATES=(Change('camping','register','prefill',2,1000),Change('maintenance','transcribe','automate',1,1500),Change('reporting','collect','automate',2,3000),Change('keys','confirm','automate',1,0))

def generate(seed,regime='normal'):
    rng=random.Random(seed); cases=[]
    counts={'normal':(50,22,40,4),'peak':(85,33,60,6),'drift':(50,22,40,4),'sparse':(5,2,4,1)}[regime]
    for f,n in zip(FLOWS,counts):
        for i in range(n):
            at=rng.randrange(0,480)
            times={'camping':(rng.randint(2,5),rng.randint(5,10)), 'maintenance':(rng.randint(2,5),rng.randint(4,8),rng.randint(12,35)), 'keys':(rng.randint(1,3),rng.randint(2,5)), 'reporting':(rng.randint(25,45),rng.randint(6,12))}[f.id]
            # Evidence unavailable under drift; runtime fallback does not peek at later values.
            valid=rng.random() < (.05 if regime=='drift' else .96)
            cases.append(Case(f'{f.id}:{i}',f.id,at,times,valid))
    return Scenario(f'{regime}:{seed}',tuple(cases),(('gate',2),('office',2),('dispatch',1),('maintenance',2)),(('gate',55),('office',65),('dispatch',60),('maintenance',75)))

def run():
    t=time.perf_counter(); train=[generate(i,r) for i in range(4) for r in ('normal','peak')]; hold=[generate(i,r) for i in range(100,110) for r in ('normal','peak')]
    report=search(FLOWS,train,CANDIDATES); valid=validate_selection(FLOWS,hold,CANDIDATES,report); drift=validate_selection(FLOWS,[generate(i,'sparse') for i in range(200,205)],CANDIDATES,report)
    # Separate evidence-loss scenario, from sparse low volume stress.
    loss=validate_selection(FLOWS,[generate(i,'drift') for i in range(300,305)],CANDIDATES,report)
    def summary(a):
        rows=a['assessment']['rows'] if a['assessment'] else []
        return dict(status=a['status'],scenarios=len(rows),cases=sum(r['base']['cases'] for r in rows),baseline_minutes=sum(r['base']['labor_minutes'] for r in rows),saved_minutes=sum(r['minutes_saved'] for r in rows),baseline_cost=sum(r['base']['modeled_cost'] for r in rows),saved_cost=sum(r['savings'] for r in rows),worst_savings=min((r['savings'] for r in rows),default=0),baseline_misses=sum(sum(f['misses'] for f in r['base']['flows'].values()) for r in rows),variant_misses=sum(sum(f['misses'] for f in r['variant']['flows'].values()) for r in rows),controls=sum(sum(r['variant']['controls'].values()) for r in rows),fallbacks=sum(sum(r['variant']['fallbacks'].values()) for r in rows),violations=sum(len(r['violations']) for r in rows))
    out=dict(training=report,holdout=valid,sparse=drift,evidence_loss=loss,summary=dict(holdout=summary(valid),sparse=summary(drift),evidence_loss=summary(loss)),seconds=time.perf_counter()-t)
    print(json.dumps({k:out[k] for k in ('summary','seconds')},indent=2)); print('selected',report['selected'],'rejected',len(report['rejected']),'valid portfolios',len(report['ranked'])); open('benchmark_counterfactual.json','w').write(json.dumps(out,indent=2))
if __name__=='__main__': run()
