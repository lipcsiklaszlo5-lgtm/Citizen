"""Reproducible, generated scenarios. Expected findings are not fed to engine."""
import csv, io, json, random, time
from collections import Counter
from pathlib import Path
from citizen import digest
from analyst import BusinessAnalyst
from nyirbator_security import demo

P='2026-11'; PREV='2026-10'

def encode(rng,org,period,rows):
    fields=['org','period','metric','unit','value'];rng.shuffle(fields)
    delimiter=rng.choice([',',';','\t']);out=io.StringIO();w=csv.DictWriter(out,fields,delimiter=delimiter);w.writeheader()
    for m,u,v in rows:w.writerow(dict(org=org,period=period,metric=m,unit=u,value=v))
    return out.getvalue().encode('utf-8-sig' if rng.random()<.5 else 'utf-8')

def run(seed=19017,n=180,save_samples=False):
    start=time.perf_counter();rng=random.Random(seed);total=Counter();classes=Counter();examples=[]
    for i in range(n):
        kind=i%6;org=('tourism','maintenance','public_safety')[(i//6)%3]
        if kind in (0,4):org='tourism'
        if kind==1:org='public_safety'
        k,u,*_=demo(contract_review=True);a=BusinessAnalyst(u)
        energy=rng.randint(10000,500000);waste=rng.randint(10,100);budget=rng.randint(500000,2000000);minutes=rng.randint(500,5000)
        base=[('energy_cost','HUF',energy),('waste_cases','count',waste)]
        cur=base+[('operating_budget','HUF',budget),('operating_cost','HUF',budget-1000),('security_required','minute',minutes),('security_verified','minute',minutes)]
        expected=set();extra=[]
        if kind==0:
            cur=[(m,u1,budget+10000 if m=='operating_cost' else v) for m,u1,v in cur];expected={'budget_review'}
        elif kind==1:
            cur=[(m,u1,waste*2 if m=='waste_cases' else v) for m,u1,v in cur];expected={'increase_review'}
        elif kind==2:
            extra=[('energy_cost','HUF',energy+1)];expected={'data_quality_review'}
        elif kind==3:
            cur=[(m,u1,v) for m,u1,v in cur if m!='security_verified']
        elif kind==4:
            cur=[(m,u1,minutes-100 if m=='security_verified' else v) for m,u1,v in cur];expected={'security_coverage_review'}
        else:
            cur.append(('energy_cost','EUR',energy));expected={'data_quality_review'}
        files=[(PREV,encode(rng,org,PREV,base)),(P,encode(rng,org,P,cur))]
        if extra:files.append((P,encode(rng,org,P,extra)))
        for j,(p,raw) in enumerate(files):
            if save_samples and i<6:
                folder=Path(__file__).parent/'fixtures_analyst'/f'case_{i}';folder.mkdir(parents=True,exist_ok=True);file=folder/f'{j}_{p}.csv';file.write_bytes(raw);raw=file.read_bytes()
            bid=a.data.ingest_csv(org,'c',p,raw,1);assert a.data.ingest_csv(org,'c',p,raw,1)==bid
            total['files']+=1
        report=a.report(org,'c',P,2);actual={f['kind'] for f in report['findings']};total['correct']+=actual==expected;total['false_findings']+=len(actual-expected);total['missed_findings']+=len(expected-actual);total['cases']+=1;classes[str(kind)]+=actual==expected
        total['auto_payments']+=report['payment_authorized'];total['audit_valid']+=k.verify()
        if kind in (0,4) and actual==expected:
            iid=a.queue_finance_review(org,'c',digest(report),P,2);assert a.queue_finance_review(org,'c',digest(report),P,2)==iid
            for tid,_ in u.offer('c',2):
                j=u._job(tid);u.accept(j['org'],'c',tid,2);u.close(j['org'],'r',tid,'synthetic review, no payment approval',3);total['closed_reviews']+=1
            assert k.verify()
        if i<6:examples.append({'case':i,'org':org,'expected':sorted(expected),'findings':report['findings'],'missing':report['current']['missing']})
        k.db.close()
    return {'seed':seed,'synthetic':True,'metrics':dict(total),'correct_by_case_type':dict(classes),'examples':examples,'elapsed_seconds':round(time.perf_counter()-start,3),'llm_calls':0}
if __name__=='__main__':
 import sys
 print(json.dumps(run(int(sys.argv[1]) if len(sys.argv)>1 else 19017,save_samples=True),ensure_ascii=False,indent=2))
