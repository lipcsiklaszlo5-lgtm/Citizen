import json, random, time
from nyirbator_security import demo
from contract_ops import ContractOps
from collections import Counter

def run(n=120,seed=1709):
 rng=random.Random(seed);metrics=Counter();cases=[];start=time.perf_counter()
 for i in range(n):
  k,u,s,x=demo(contract_review=True);m=ContractOps(u);duration=rng.randrange(30,241);rate=rng.randrange(1500,6001);kind=['clean','gap','overlap','duplicate','unconfirmed','amount'][i%6];P='security_provider';C='tourism'
  m.provision(dict(id='sample',provider=P,client=C,rate=rate,mode='sandbox',windows=[dict(site='fictional-A',start=0,end=duration),dict(site='fictional-B',start=0,end=duration)]))
  spans=[('a','fictional-A','g1',0,duration,True),('b','fictional-B','g2',0,duration,True)]
  if kind=='gap':spans[0]=('a','fictional-A','g1',0,duration-rng.randrange(1,duration),True)
  if kind=='overlap':spans[1]=('b','fictional-B','g1',0,duration,True)
  if kind=='duplicate':spans.append(('c','fictional-A','g2',0,duration,True))
  if kind=='unconfirmed':spans[0]=('a','fictional-A','g1',0,duration,False)
  for id,site,worker,a,b,confirmed in spans:
   m.claim(P,'c','sample',dict(id=id,site=site,worker=worker,start=a,end=b,evidence='fictional'),duration)
   if confirmed:m.confirm(C,'r','sample',id,duration+1)
  minutes=sum(b-a for _,_,_,a,b,_ in spans);amount=(minutes*rate+30)//60
  if kind=='amount':amount+=rng.randrange(1,501)
  r=m.reconcile(C,'c','sample',dict(ref='invoice',minutes=minutes,amount=amount),duration+2)
  expected=kind!='clean';flag=r['status']=='review_required';metrics['correct']+=flag==expected;metrics['false_clear']+=expected and not flag;metrics['false_flag']+=flag and not expected;metrics['flagged']+=flag;metrics['consistent']+=not flag;metrics['claims']+=len(spans);metrics['audit_events']+=k.anchor()[0];metrics['valid_chains']+=k.verify();metrics['payment_authorized']+=r['payment_authorized']
  if flag:
   tid,_=u.offer('c',duration+2)[0];u.accept(C,'c',tid,duration+2);u.close(C,'r',tid,'synthetic review completion',duration+3);metrics['review_receipts']+=len(x.reconcile(C,'r',duration+3));assert k.verify()
  cases.append({'scenario':kind,'expected_review':expected,'result':r});k.db.close()
 return {'synthetic':True,'seed':seed,'cases':n,**metrics,'seconds':round(time.perf_counter()-start,3),'llm_calls':0,'details':cases}
if __name__=='__main__':print(json.dumps(run(),indent=2))
