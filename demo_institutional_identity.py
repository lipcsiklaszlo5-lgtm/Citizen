"""Synthetic, reproducible institutional access example; no real user data."""
import json,tempfile
from pathlib import Path
from local_auth import LocalAuth,AuthDenied
from work_demo import open_demo,ORGS
from city_capacity import COMMAND
from citizen import Rejected

def run():
 with tempfile.TemporaryDirectory() as d:
  w=open_demo(Path(d)/'demo.db');wall=[1000];clock=[0];a=LocalAuth(w,lambda:clock[0],lambda:wall[0]);w.principal_guard=a.authorize_principal;w.u.city_scope_guard=a.city_scope
  pw='synthetic-example-only';a.provision('demo-worker','tourism','c',pw);a.grant('demo-worker','maintenance','c',1005)
  token,i=a.login('demo-worker',pw);primary=i['org'];secondary=a.switch(token,'maintenance')['org'];a.switch(token,primary)
  own=w.watch('tourism','c','Mutasd a feladatokat',1,2);temp=w.watch('maintenance','c','Mutasd a feladatokat',1,2);before=len(w.tick(3));wall[0]=1005;after=len(w.tick(4))
  active=a.memberships('demo-worker');temp_runs=w.db.execute('SELECT count(*) FROM work_watch_runs WHERE watch=?',(temp,)).fetchone()[0]
  a.provision('demo-director','dispatch','d',pw)
  for org in ORGS:
   if org!='dispatch':a.grant('demo-director',org,'d')
  t=w.submit('dispatch','d',COMMAND,5);report=w.run('dispatch','d',t,5)['data']['city_capacity'];a.revoke('demo-director','maintenance');visible=[x['id'] for x in w.history('dispatch','d')]
  try:w.inspect('dispatch','d',t);denied=False
  except Rejected:denied=True
  result={'mode':'synthetic','primary_workspace':primary,'secondary_workspace':secondary,'active_workspaces_after_expiry':[x['org'] for x in active],'watch_reports_before_expiry':before,'watch_reports_after_expiry':after,'expired_watch_total_runs':temp_runs,'city_report_scope':report['scope'],'city_open_jobs':report['open_count'],'city_report_visible_after_revocation':t in visible,'direct_read_denied_after_revocation':denied,'audit_chain_valid':w.k.verify()}
  w.db.close();return result
if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False,indent=2))
