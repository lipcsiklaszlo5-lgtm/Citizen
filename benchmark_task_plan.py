"""Exhaustive capability combinations; synthetic data, not open-ended NLU."""
import itertools,json,time,random
from task_plan import GOALS,render
from test_work import make,O,P,raw
from responsibility import Responsibility
from test_responsibility import drain

def run(seed=62032):
 rng=random.Random(seed);started=time.perf_counter();records=[]
 combinations=[list(g) for n in range(1,5) for g in itertools.combinations(GOALS,n)]
 for goals in combinations:
  for attach in (False,True):
   k,w,a=make();order=goals[:];rng.shuffle(order)
   clauses=[GOALS[g] for g in order];text=P+': '+' és '.join(clauses)
   files=[{'name':'coverage.csv','period':P,'raw':raw([('security_required','minute',60),('security_verified','minute',rng.randint(0,59))])}] if attach else []
   t=w.submit(O,'c',text,2,files=files,assumptions=a if 'strategy' in goals else None);drain(w,Responsibility(w),2);r=w.inspect(O,'c',t);result=r['result'];assert result['status']==('awaiting_review' if 'strategy' in goals else 'complete');assert not w.u.inbox(O,'c')
   steps=[s['step'] for s in result['steps']];assert steps==r['planned_steps'];assert ('plan_and_check' in steps)==('strategy' in goals);assert ('read_scoped_inbox' in steps)==('inbox' in goals);assert ('stage_documents' in steps)==attach;assert ('analyze' in steps)==bool(attach or set(goals)&{'analysis','strategy'});assert ('reconcile_existing_snapshots' in steps)==bool(set(goals)&{'contracts','strategy'});assert k.verify()
   records.append({'goals':goals,'attachment':attach,'text':text,'steps':steps,'status':result['status'],'chain_valid':True,'audit_events':k.anchor()[0]});k.db.close()
 return {'seed':seed,'synthetic':True,'cases':len(records),'steps':sum(len(r['steps']) for r in records),'fixed_five_step_reference':len(records)*5,'review_candidates':sum(r['status']=='awaiting_review' for r in records),'read_only_completed':sum(r['status']=='complete' for r in records),'audit_events':sum(r['audit_events'] for r in records),'valid_chains':sum(r['chain_valid'] for r in records),'seconds':round(time.perf_counter()-started,3),'records':records}
if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False,indent=2))
