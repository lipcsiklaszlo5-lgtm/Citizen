"""Synthetic end-to-end loopback demo; no live data or external systems."""
import json,re,subprocess,sys,tempfile,urllib.request,urllib.error
from pathlib import Path
from work_demo import open_demo,ORGS
from local_auth import LocalAuth
from test_site_intelligence import raw,P
from test_city_scenario import Q

def main():
 with tempfile.TemporaryDirectory() as temp:
  path=Path(temp)/'demo.db';w=open_demo(path);auth=LocalAuth(w);password='Synthetic-test-password-44';auth.provision('demo-leader','dispatch','d',password)
  for org in ORGS:
   if org!='dispatch':auth.grant('demo-leader',org,'d')
  for i,(org,site) in enumerate(sorted(w.sites.sites)):
   w.sites.ingest_many(org,'c',site,[(P,raw(site,v={'operating_budget':10000+i*1000,'operating_cost':9000+i*1500},org=org))],1)
  w.db.close()
  def session(denied=False):
   p=subprocess.Popen([sys.executable,'work_secure.py','--db',str(path),'serve','--port','0'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
   try:
    url=p.stdout.readline().strip().split()[-1];html=urllib.request.urlopen(url,timeout=10).read().decode();token=re.search("const token='([^']+)'",html)[1]
    def request(action,cookie='',**extra):
     req=urllib.request.Request(url+'/api',data=json.dumps({'action':action,**extra}).encode(),headers={'Content-Type':'application/json','X-Citizen-Token':token,'Cookie':cookie})
     try:
      with urllib.request.urlopen(req,timeout=10) as f:return f.status,json.load(f),f.headers.get('Set-Cookie','').split(';')[0]
     except urllib.error.HTTPError as e:return e.code,json.load(e),''
    status,_,c=request('login',username='demo-leader',password=password);assert status==200
    if denied:
     status,history,_=request('history',c);assert status==200 and history['tasks']==[]
     assert request('submit',c,text=Q)[0]==400
     return {'historical_result_hidden':True,'new_scenario_denied':True}
    status,t,_=request('submit',c,text=Q);assert status==200 and t['result']['status']=='complete';b=t['result']['data']['city_scenario'];assert b['coverage']['complete_sites']==9 and len(b['scenarios'])==4 and not b['action_authorized'];assert request('watch',c,text=Q,interval=60)[0]==200
    return {'status':status,'coverage':b['coverage'],'scenarios':[{k:z[k] for k in ('cut_pct','total_budget_huf','historical_cost_huf','uniform_gap_huf','pooled_gap_huf')} for z in b['scenarios']],'timed_watch_created':True,'manual_hospitality_panel_disabled':'hospitalityExperiment=false' in html,'action_authorized':b['action_authorized']}
   finally:p.terminate();p.communicate(timeout=10)
  first=session();w=open_demo(path);LocalAuth(w).revoke('demo-leader','maintenance');w.db.close();second=session(True);w=open_demo(path);verified=w.k.verify();w.db.close();print(json.dumps({'synthetic_http_demo':True,'before_revocation':first,'after_revocation':second,'ledger_verified':verified},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
