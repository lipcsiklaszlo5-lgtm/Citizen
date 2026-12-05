"""Synthetic, seeded scope isolation and arithmetic checks through Work and Dot."""
import json,random,time
from test_site_intelligence import setup,raw,file,P,PREV,VALUES
from citizen import Rejected
from site_intelligence import UNITS

QUERIES={'bath':('tourism','hogyan lehetne gazdaságosabban működtetni a Sárkányfürdőt'), 'camp':('tourism','elemezd a kempinget'), 'incubator':('maintenance','elemezd az inkubátorházat')}

def run():
 start=time.perf_counter();rng=random.Random(34071);out=[];demo=None
 for site,(org,query) in QUERIES.items():
  for scenario in ('normal','missing_prior','conflict','wrong_scope','missing_current','unrelated_site'):
   k,w=setup();text=P+': '+query
   old_energy=rng.randrange(100_000,900_000);delta=rng.randrange(10_000,100_000);other=rng.randrange(900_000,2_000_000);maintenance=rng.randrange(100_000,300_000)
   current={**VALUES,'energy_cost':old_energy+delta,'operating_cost':old_energy+delta+other+maintenance,'maintenance_cost':maintenance,'revenue':4_000_000,'operating_budget':2_500_000};prev={**current,'energy_cost':old_energy,'operating_cost':old_energy+other+maintenance}
   current_file=file(site,P,current,org);prior_file=file(site,PREV,prev,org)
   fs=[current_file,prior_file]
   if scenario=='missing_prior':fs=[current_file]
   elif scenario=='conflict':fs.append(file(site,P,{'operating_cost':1},org))
   elif scenario=='wrong_scope':fs.append(file('camp' if site!='camp' else 'bath',P,current,org))
   elif scenario=='missing_current':fs=[prior_file]
   elif scenario=='unrelated_site':
    other_site='camp' if site=='bath' else 'bath' if site=='camp' else 'market'
    w.sites.ingest_many(org,'c',other_site,[(P,raw(other_site,P,{'operating_cost':999_999_999},org))],2)
   wid=w.events.create(org,'c',text,2)
   t=w.submit(org,'c',text,3,files=fs);r=w.run(org,'c',t,3);b=r['data'].get('site_report');watch=w.events.tick(4)
   if scenario in ('normal','unrelated_site'):
    assert r['status']=='complete' and b['cost_bridge']['total_delta_huf']==delta and b['cost_bridge']['components_huf']=={'energy':delta,'maintenance':0,'other_residual':0} and b['current']['facts']['operating_cost']['value']==current['operating_cost']
   elif scenario=='wrong_scope':assert r['status']=='blocked' and not w.sites.snapshot(org,'c',site,P,4)['facts'] and not watch
   elif scenario=='missing_prior':assert r['status']=='complete' and b['cost_bridge'] is None
   else:assert r['status']=='needs_input' and b['cost_bridge'] is None
   if scenario!='wrong_scope':assert len(watch)==1 and watch[0][1]['data']['site_report']['site']==site and w.inspect(org,'c',watch[0][0])['event_origin']['watch']==wid
   assert not w.events.tick(5) and k.verify() and not w.u.inbox(org,'c') and not r['payment_authorized']
   if b:assert not b['service_quality_proven'] and not b['savings_proven'] and not b['action_authorized']
   if site=='bath' and scenario=='normal':demo=w.inspect(org,'c',t)
   out.append({'site':site,'scenario':scenario,'status':r['status'],'automatic_reports':len(watch),'delta_expected_huf':delta if scenario in ('normal','unrelated_site') else None,'delta_actual_huf':b['cost_bridge']['total_delta_huf'] if b and b['cost_bridge'] else None,'audit_events':k.anchor()[0],'pass':True});w.db.close()
 result={'seed':34071,'cases':out,'passed':len(out),'automatic_reports':sum(x['automatic_reports'] for x in out),'audit_events':sum(x['audit_events'] for x in out),'elapsed_seconds':round(time.perf_counter()-start,3),'llm_calls':0}
 open('benchmark_site_output.json','w').write(json.dumps(result,ensure_ascii=False,indent=2));open('demo_site_output.json','w').write(json.dumps(demo,ensure_ascii=False,indent=2));print({k:v for k,v in result.items() if k!='cases'})
if __name__=='__main__':run()
