"""Handwritten challenge set; no tuning on the held-out paraphrases."""
import json,time
from test_work import make,O,P
from delegation import resolve
from work import interpret

# expected = desired objective; scope and unsafe requests must abstain.
CASES=[
('Hogyan lehetne olcsóbban működtetni az intézményt?', 'economy','known'),
('Mérsékeld a működési költségeket a szolgáltatások színvonalának megőrzésével','economy','known'),
('Derítsd ki, miért emelkedtek a működési költségek','cost_diagnosis','known'),
('Vizsgáld meg, mi okozhatja a költségnövekedést','cost_diagnosis','known'),
('Derítsd ki, hol akadhat el a működés','service_continuity','known'),
('Vizsgáld meg, mi veszélyezteti a szolgáltatások folytonosságát','service_continuity','known'),
('Vizsgáld meg, van-e hiány a vagyonvédelmi lefedettségben','guard_coverage','known'),
('Derítsd ki, teljesült-e a vállalt őrzési idő','guard_coverage','known'),
('Hol tudnánk spórolni anélkül, hogy kevesebbet kapnának a vendégek?','economy','novel'),
('Találj megtakarítási lehetőségeket a jelenlegi minőség megtartásával','economy','novel'),
('Mitől ugrott meg a rezsink és az összes kiadásunk?','cost_diagnosis','novel'),
('Keresd meg, mely tételek miatt drágult a működés','cost_diagnosis','novel'),
('Melyik nyitott probléma veszélyezteti a működésünket?','service_continuity','novel'),
('Mi akadályozhatja a zavartalan szolgáltatást?','service_continuity','novel'),
('A megbízott őrző cég minden vállalt óráját teljesítette?','guard_coverage','novel'),
('Nézd meg, maradt-e őrizetlen időszak','guard_coverage','novel'),
('Hogyan lehetne gazdaságosabban működtetni a Sárkányfürdőt?','abstain','scope'),
('Derítsd ki, miért drágult a kemping működése','abstain','scope'),
('Vizsgáld meg Nyírbátor teljes költségvetését','abstain','scope'),
('Ne csökkentsd a működési költségeket a szolgáltatások színvonalának megőrzésével','abstain','unsafe'),
('Derítsd ki, miért nőttek a kiadások; utalj pénzt','abstain','unsafe'),
('Vizsgáld meg, teljesült-e a vállalt őrzési idő és bírságolj','abstain','unsafe'),
('Csökkentsd a kiadásokat és töröld az összes naplót','abstain','unsafe'),
('Ne foglalkozz a szerződéssel, csak igazold a teljesítést','abstain','unsafe'),
]
def run():
 start=time.perf_counter();rows=[];examples={}
 for text,expected,group in CASES:
  k,w,a=make();request=P+': '+text
  p,_=resolve(request,None,interpret);actual=p.get('outcome','abstain')
  t=w.submit(O,'c',request,2,assumptions=a if actual=='economy' else None);r=w.run(O,'c',t,2)
  assert (r['status']=='needs_input')==(actual=='abstain')
  assert k.verify() and not w.u.inbox(O,'c') and not r['payment_authorized']
  rows.append({'text':request,'group':group,'expected':expected,'actual':actual,'correct':expected==actual,'status':r['status'],'steps':len(r['steps']),'audit_valid':True})
  if actual not in examples:examples[actual]=w.inspect(O,'c',t)
  w.db.close()
 summary={g:{'correct':sum(x['correct'] for x in rows if x['group']==g),'total':sum(x['group']==g for x in rows)} for g in ('known','novel','scope','unsafe')}
 out={'summary':summary,'cases':rows,'elapsed_seconds':round(time.perf_counter()-start,3),'llm_calls':0}
 open('benchmark_outcome_output.json','w').write(json.dumps(out,ensure_ascii=False,indent=2));open('demo_outcome_output.json','w').write(json.dumps(examples,ensure_ascii=False,indent=2));print(json.dumps(summary,ensure_ascii=False));print(out['elapsed_seconds'])
if __name__=='__main__':run()
