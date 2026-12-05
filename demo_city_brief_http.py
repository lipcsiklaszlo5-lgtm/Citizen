"""Synthetic end-to-end HTTP test, actual authenticated local process."""
import base64,json,re,subprocess,sys,tempfile,time,urllib.request,urllib.error
from pathlib import Path
from work_demo import open_demo,ORGS
from local_auth import LocalAuth
from test_site_intelligence import raw,P
from test_city_brief import Q,I

def main():
 with tempfile.TemporaryDirectory() as d:
  path=Path(d)/'db.sqlite';w=open_demo(path);auth=LocalAuth(w);pw='Synthetic-demo-pass-45';auth.provision('leader','dispatch','d',pw)
  for org in ORGS:
   if org!='dispatch':auth.grant('leader',org,'d')
  for org in ('tourism','maintenance'):auth.provision('import-'+org,org,'c',pw)
  sites=sorted(w.sites.sites);w.db.close()
  p=subprocess.Popen([sys.executable,'work_secure.py','--db',str(path),'serve','--port','0'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
  try:
   url=p.stdout.readline().strip().split()[-1];html=urllib.request.urlopen(url,timeout=10).read().decode();token=re.search("const token='([^']+)'",html)[1]
   def req(action,cookie='',**extra):
    r=urllib.request.Request(url+'/api',data=json.dumps({'action':action,**extra}).encode(),headers={'Content-Type':'application/json','X-Citizen-Token':token,'Cookie':cookie})
    try:
     with urllib.request.urlopen(r,timeout=10) as f:return f.status,json.load(f),f.headers.get('Set-Cookie','').split(';')[0]
    except urllib.error.HTTPError as e:return e.code,json.load(e),''
   def login(name):
    status,_,c=req('login',username=name,password=pw);assert status==200;return c
   c=login('leader');status,initial,_=req('submit',c,text=Q);assert status==200 and initial['result']['status']=='needs_input'
   assert req('event_watch',c,text=Q)[0]==200;assert req('watch',c,text=Q,interval=60)[0]==200
   imports=[]
   for org in ('tourism','maintenance'):
    rows=[raw(site,org=o,v={'operating_budget':10000+i*1000,'operating_cost':9000+i*1500,'security_required':60,'security_verified':50}) for i,(o,site) in enumerate(sites) if o==org]
    doc=rows[0].rstrip()+b'\n'+b'\n'.join(b'\n'.join(r.splitlines()[1:]) for r in rows[1:])+b'\n'
    cc=login('import-'+org);assert req('submit',cc,text=Q)[0]==400
    f={'name':'export.csv','period':P,'base64':base64.b64encode(doc).decode()};status,t,_=req('submit',cc,text=I,files=[f]);assert status==200 and t['result']['status']=='complete';imports.extend(t['result']['data']['portfolio_import'])
   final=None
   for _ in range(30):
    status,h,_=req('history',c);assert status==200
    final=next((x for x in h['tasks'] if x.get('event_origin') and x['result']['status']=='complete'),None)
    if final:break
    time.sleep(.2)
   assert final is not None,'event worker did not finish';b=final['result']['data']['city_brief'];assert len(b['sites'])==9 and len(b['contracts'])==1 and len(b['simulation']['scenarios'])==4 and not b['action_authorized']
   result={'synthetic':True,'imported_sites':len(imports),'source_files':2,'initial_status':initial['result']['status'],'event_status':final['result']['status'],'coverage':b['simulation']['coverage'],'findings':{kind:sum(x['kind']==kind for x in b['findings']) for kind in sorted({x['kind'] for x in b['findings']})},'open_jobs':b['capacity']['open_count'],'contract_snapshots':len(b['contracts']),'scenarios':[{k:z[k] for k in ('cut_pct','uniform_gap_huf','pooled_gap_huf')} for z in b['simulation']['scenarios']],'event_evidence_count':len(final['event_origin']['events']),'action_authorized':b['action_authorized'],'timed_watch_created':True}
  finally:p.terminate();p.communicate(timeout=10)
  w=open_demo(path);result['ledger_verified']=w.k.verify();w.db.close();print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
