"""Synthetic independent test cases. The oracle stays outside dispatch. No real city data."""
import random,time,json,sys
from test_dispatch import make,send,count
from citizen import Rejected

def run(seed=19221,n=250):
 rng=random.Random(seed);k,o,d=make(); totals={x:0 for x in ('reports','correct_routes','verified_links','correct_holds','wrong_routes','wrong_links','missing_or_incorrect_holds','review_linked','review_separate','jobs_closed','integrity')}; start=time.perf_counter(); plans=[]
 templates=[('lighting','L1',['A lámpa hibás.','Közvilágítás hibás a téren.']),('water','P1',['Vízszivárgás a parkban.','Csőtörés történt.']),('waste','W1',['Illegális hulladék van itt.','Szemétlerakás a parkban.'])]
 def check(a,want,case=None,category=None):
  totals['reports']+=1
  if a['state']=='routed':
   actual=k.db.execute('SELECT category FROM dispatch_cases WHERE id=?',(a['case_id'],)).fetchone()[0]
   totals['correct_routes' if want=='routed' and actual==category else 'wrong_routes']+=1
  elif a['state']=='linked':totals['verified_links' if want=='linked' and a['case_id']==case else 'wrong_links']+=1
  else:totals['correct_holds' if want=='review' else 'missing_or_incorrect_holds']+=1
 for i in range(n):
  cat,asset,phrases=rng.choice(templates);t=i*200;ep=f'episode-{seed}-{i}';txt=rng.choice(phrases);src=rng.choice(['dispatch','tourism'])
  a=send(d,f'{i}-first',text=txt,asset=asset,now=t,episode=ep,src=src);check(a,'routed',category=cat)
  b=send(d,f'{i}-duplicate',text=rng.choice(phrases),asset=asset,now=t+1,episode=ep,src='tourism' if src=='dispatch' else 'dispatch');check(b,'linked',case=a['case_id'])
  c=send(d,f'{i}-ambiguous',text=txt,asset=asset,now=t+2);check(c,'review')
  # Simulated independent human check: half really same event, half new event. Engine receives decision not ground truth label elsewhere.
  same=rng.choice([True,False]);d.review('r',c['id'],t+3,link=a['case_id'] if same else None,note='synthetic independent site check');totals['review_linked' if same else 'review_separate']+=1
  bad=rng.choice(['tűz és lámpa hibás','nem történt csőtörés','furcsa jelenség','lámpa hibás és vízszivárgás','talán csőtörés']);e=send(d,f'{i}-uncertain',text=bad,asset=asset,now=t+4);check(e,'review')
  # Drain all visible jobs with real operational engine and independent simulated closure.
  now=t+5
  while True:
   offered=o.offer('c',now,strategy='optimized')
   if not offered:break
   for jid,_ in offered:
    org=o._job(jid)['org'];o.accept(org,'c',jid,now);o.close(org,'r',jid,'synthetic verified work',now+1);totals['jobs_closed']+=1
   now+=2
  assert d.status(src,'c',a['id'])['progress']=='completed'
 totals['integrity']=int(k.verify()); totals['cases']=count(k,'dispatch_cases');totals['audit_events']=count(k,'events');totals['pending_human_review']=len(d.queue('r'));totals['runtime_seconds']=round(time.perf_counter()-start,3);totals['seed']=seed
 # Out-of-template realistic counterexamples: measure actual errors rather than quietly omit them.
 probes=[('A lámpa hibás volt, de tegnap megjavították.','review'),('Nem világít a lámpa.','routed'),('Füst jön a szekrényből, lámpa hibás.','review'),('Az útburkolat megsüllyedt.','review'),('A lámpa hibás?','review'),('Vízszivárgás gyanúja merült fel.','review')]
 results=[]
 for i,(text,want) in enumerate(probes):
  x=send(d,'probe'+str(i),text=text,now=n*200+i*200,asset='L1');results.append(dict(text=text,expected=want,actual=x['state'],reason=x['reason'],pass_=x['state']==want))
 fresh=[('A lámpa meghibásodott, sötét van.','routed'),('Szerintem lámpa hibás, ellenőrizni kellene.','review'),('Közvilágítás hibás, a kábel a földön van.','review'),('Csőtörés? Nem tudom.','review'),('A parkban illegális hulladékot jelentettek tavaly.','review'),('Szemétlerakás a parkban.','routed')]
 fresh_results=[]
 for i,(text,want) in enumerate(fresh):
  x=send(d,'fresh'+str(i),text=text,now=(n+10+i)*200,asset='L1');fresh_results.append(dict(text=text,expected=want,actual=x['state'],reason=x['reason'],pass_=x['state']==want))
 return {'main':totals,'adversarial':results,'new_counterexamples':fresh_results}
if __name__=='__main__':
 out=run(int(sys.argv[1]) if len(sys.argv)>1 else 19221);print(json.dumps(out,ensure_ascii=False,indent=2))
