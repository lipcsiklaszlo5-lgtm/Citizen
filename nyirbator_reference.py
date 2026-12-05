"""Public facts separately from explicitly synthetic, opt-in operations. Offline."""
import json
from pathlib import Path
from citizen import Kernel, Rejected, digest
from urban import UrbanOps
from facility import FacilityOps, KINDS
from dispatch import Dispatch
from unified import UnifiedCity
from prediction import PredictionOps,fit
from benchmark_prediction import make as make_series
from dataclasses import replace

P=Path(__file__).parent

def load():return json.loads((P/'nyirbator_public.json').read_text())

def validate(p):
    ids={o['id'] for o in p['organizations']}; sites={f['id'] for f in p['facilities']}
    if len(ids)!=len(p['organizations']) or len(sites)!=len(p['facilities']):raise Rejected('duplicate identity')
    for o in p['organizations']:
        if o['parent'] and o['parent'] not in ids:raise Rejected('unknown parent')
    for f in p['facilities']:
        if f['operator'] not in ids:raise Rejected('unknown operator')
    for row in p['organizations']+p['facilities']+p['metrics']+p['processes']:
        if row['source'] not in p['sources']:raise Rejected('missing provenance')
    for x in p['processes']:
        if x['owner'] not in ids or x['activation']!='review_only' or not x['missing']:raise Rejected('unapproved process')
    m={x['id']:x['value'] for x in p['metrics']}
    if len(m)!=len(p['metrics']):raise Rejected('duplicate metric')
    for y in (2024,2025):
        if sum(m[f'arrears_{y}_{i}'] for i in ('housing','incubator','nonresidential'))!=m[f'arrears_{y}_total']:raise Rejected('arrears totals')
    if m['budget_revenue']+m['financing_revenue']!=m['total_revenue'] or m['budget_expense']+m['financing_expense']!=m['total_expense']:raise Rejected('budget totals')
    return p

def install_public(k,p):
    validate(p)
    k.db.execute('CREATE TABLE IF NOT EXISTS public_profile(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL, hash TEXT NOT NULL)')
    h=digest(p)
    with k.db:
        old=k.db.execute('SELECT hash FROM public_profile').fetchone()
        if old:
            if old[0]!=h:raise Rejected('public profile update requires version review')
            return
        k.db.execute('INSERT INTO public_profile VALUES(1,?,?)',(json.dumps(p,ensure_ascii=False,sort_keys=True),h))
        k._append('city','public_profile:'+h,{'kind':'public_reference','hash':h,'not_authority':True})

def public_summary(p):
    validate(p);m={x['id']:x['value'] for x in p['metrics']}
    return {'organizations':len(p['organizations']),'facilities':len(p['facilities']),'processes':len(p['processes']),'metrics':len(m),'source_urls':len(p['sources']), 'arrears_increase_huf':m['arrears_2025_total']-m['arrears_2024_total'],'arrears_increase_pct':round(100*(m['arrears_2025_total']/m['arrears_2024_total']-1),2),'budget_total_huf':m['total_expense'],'live_balance':None,'live_jobs_authorized':0}

def make_demo(p):
    validate(p);k=Kernel();install_public(k,p);spec=json.loads((P/'nyirbator.json').read_text());spec['name']='Citizen sandbox – not a real municipal policy'
    orgs=[o['id'] for o in p['organizations']]+['dispatch']
    for o in orgs:
        k.install(o,spec)
        for a,r in [('c','coordinator'),('r','reviewer'),('d','director')]:k.actor(o,a,r)
    k.actor('dispatch','dispatch_service','coordinator')
    routes={('dispatch','waste_check'):('maintenance','field',3,120),('dispatch','waste_remove'):('maintenance','tech',2,480),('dispatch','lighting_check'):('maintenance','tech',3,120),('social','repair_request'):('maintenance','tech',3,180),('culture','event_support'):('maintenance','tech',2,360),('tourism','pump_check'):('tourism','tech',4,90),('maintenance','arrears_reconcile'):('finance','review',2,480)}
    for kind in KINDS:routes['maintenance',kind]=('maintenance','review' if kind in ('budget_review','obligation_review','meter_gap_review','meter_reset_review') else 'tech',3,240)
    for kind in ('weekly_capacity_or_budget','daily_capacity','forecast_review','measurement_anomaly'):routes['maintenance','prediction_'+kind]=('maintenance','review',3,240)
    # Artificial resource pools, never inferred from public staffing figures.
    res={'demo_tech':('maintenance',{'tech'},{'maintenance','tourism'}),'demo_tourism':('tourism',{'tech'},{'tourism'}),'demo_field':('maintenance',{'field'},{'maintenance'}),'demo_review':('maintenance',{'review'},{'maintenance'}),'demo_finance':('finance',{'review'},{'finance'})}
    u=UrbanOps(k,routes,res,duration_estimates={cat:15 for _,cat in routes})
    d=Dispatch(u,sources={'dispatch'},sites={'market':{'demo-lamp'},'depot':{'demo-waste'}},rules={'waste':(['illegális hulladék'],['waste_check','waste_remove']),'lighting':(['lámpa'],['lighting_check'])},approved_texts={'waste':['Illegális hulladék van itt.'],'lighting':['A lámpa hibás.']})
    f=FacilityOps(u,{('maintenance','demo-meter') : ('market','m3',100,50000,15)},{('maintenance','demo-inspection'):('incubator',9,1)})
    return k,u,d,f,UnifiedCity(u),orgs

def run():
    p=load();k,u,d,f,x,orgs=make_demo(p);now=9*10080
    for w in range(10):f.record('maintenance','c','demo-meter',w,100*w+(150 if w==9 else 0),'synthetic',w*10080)
    f.assess('maintenance','c','demo-meter',9,now);f.scan_obligations('maintenance','c',9,now)
    r=d.ingest('dispatch','c','demo-waste','Illegális hulladék van itt.','depot','demo-waste',now,episode='demo-episode');assert r['state']=='routed'
    for org,cat,site in [('social','repair_request','social_site'),('culture','event_support','culture_site'),('tourism','pump_check','bath'),('maintenance','arrears_reconcile','incubator')]:u.report(org,'c','demo-'+cat,[cat],site,now)
    s=replace(make_series(123,'maintenance'),org='maintenance');pred=PredictionOps(k,{(s.org,s.site,s.metric):{'unit':s.unit,'owner':'r','weekly_limit':120}})
    for tid in pred.publish(s.org,'c',s,fit(s),210,now):u.from_prediction(s.org,'c',tid,now)
    count=0
    while True:
        offers=u.offer('c',now,strategy='priority')
        if not offers:break
        for tid,res in offers:
            j=u._job(tid);u.accept(j['org'],'c',tid,now);u.close(j['org'],'r',tid,'synthetic completion',now+15);count+=1
        now+=15
    assert not k.db.execute("SELECT 1 FROM urban_jobs WHERE state!='closed'").fetchone()
    receipts=sum(len(x.reconcile(o,'r',now)) for o in orgs)
    result={'public':public_summary(p),'demo':{'synthetic':True,'jobs_closed':count,'receipts':receipts,'audit_events':k.anchor()[0],'chain_valid':k.verify(),'origins':{r[0]:r[1] for r in k.db.execute("SELECT json_extract(body,'$.origin'),count(*) FROM urban_incidents GROUP BY 1")},'overview':x.overview('d',orgs,now)}}
    k.db.close();return result
if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False,indent=2))
