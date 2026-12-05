"""Local-only synthetic Work demonstration. No production authentication."""
import argparse,base64,json,secrets,time,webbrowser,re
from http.cookies import SimpleCookie
from local_auth import LocalAuth,AuthDenied,AuthThrottled
from http.server import HTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from citizen import Kernel,Rejected,canonical
from nyirbator_security import demo
from urban import UrbanOps
from contract_ops import ContractOps
from work import Work,EXAMPLES,interpret
from responsibility import Responsibility

ROOT=Path(__file__).parent
ORGS=('tourism','dispatch','maintenance','public_safety','security_provider')
ACTORS=('c','r','d')
SECURE_ACTORS=ACTORS+('g1','g2','holder','other')

def open_demo(path):
 k0,u0,sec,_=demo(contract_review=True)
 k=Kernel(path)
 if not k.db.execute('SELECT count(*) FROM models').fetchone()[0]:
  ContractOps(u0).provision({'id':'demo-guarding','provider':'security_provider','client':'tourism','rate':3500,'mode':'sandbox','windows':[{'site':'demo-facility','start':0,'end':60}]})
  w=Work(u0)
  for period,values in [('2026-10',{'operating_cost':10000,'energy_cost':2000,'maintenance_cost':1000}),('2026-11',{'operating_cost':11000,'energy_cost':2500,'maintenance_cost':1000,'operating_budget':15000,'receivables':1000000})]:
   raw=('org;period;metric;unit;value\n'+'\n'.join(f'tourism;{period};{m};HUF;{v}' for m,v in values.items())).encode();w.s.a.data.ingest_csv('tourism','c',period,raw,1)
  sec.note('dispatch','c','demo-public','demo-waste','waste','synthetic',1);sec.route('dispatch','c','demo-public','demo-waste',1)
  sec.note('security_provider','g1','demo-facility','demo-maint','maintenance','synthetic',1);sec.route('security_provider','c','demo-facility','demo-maint',1)
  k0.db.backup(k.db)
 u=UrbanOps(k,u0.routes,u0.resources,center=u0.center,shared_sites=u0.shared_sites,duration_estimates=u0.duration_estimates);k0.db.close()
 from security_ops import SecurityOps
 SecurityOps(u,sec.access)
 from site_intelligence import demo_sites
 return Work(u,sites=demo_sites())

DEMO_ASSUMPTIONS={'stress_pct':10,'future_budgets':[15000,15000],'capacity':[10,10],'basis':'Kifejezetten mesterséges demófeltételezés, nem valós intézményi adat','options':[{'id':'demo-efficiency','bucket':'energy','cost':[100,0],'hours':[2,0],'savings':{'normal':[0,250],'stress':[0,200]},'group':'','approved_candidate':True,'service_unchanged':True}]}

def build_server(path,port=8765,language_adapter=None,*,authenticated=False,experimental_hospitality=False,forwarded_origin=None,private_demo_password=None):
 if forwarded_origin is not None:
  if not authenticated or experimental_hospitality or not re.fullmatch(r"https://[a-z0-9][a-z0-9.-]*\.[a-z]{2,63}",forwarded_origin):raise ValueError("invalid private demo origin")
 if private_demo_password is not None and (not authenticated or not forwarded_origin or not re.fullmatch(r'https://[a-z0-9-]+-[0-9]+\.app\.github\.dev',forwarded_origin) or Path(path).name!='citizen_preview.sqlite'):raise ValueError('synthetic private demo only')
 w=open_demo(path)
 if not authenticated and w.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='work_accounts'").fetchone():
  w.db.close();raise Rejected('authenticated database requires work_secure.py')
 w.experimental_hospitality=experimental_hospitality
 w.language_adapter=language_adapter;token=secrets.token_urlsafe(32);worker=Responsibility(w)
 auth=LocalAuth(w) if authenticated else None
 if auth:
  w.principal_guard=auth.authorize_principal
  w.u.city_scope_guard=auth.city_scope
 from frontline import Frontline
 frontline=Frontline(w,auth) if auth else None
 next_tick=time.monotonic()+1
 def clock():return int(time.time()//60)
 class Server(HTTPServer):
  def service_actions(self):
   nonlocal next_tick
   if time.monotonic()<next_tick:return
   next_tick=time.monotonic()+1
   for name,run in [('missions',worker.tick),('timed watches',w.tick),('event watches',w.events.tick)]:
    try:run(clock())
    except Exception as e:w.db.rollback();print(name+' tick failed:',type(e).__name__)
 class H(BaseHTTPRequestHandler):
  def send(self,status,data,ctype='application/json; charset=utf-8',cookie=None):
   if not isinstance(data,bytes):data=canonical(data).encode()
   self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'");
   if cookie is not None:self.send_header('Set-Cookie',cookie+('; Secure' if forwarded_origin else ''))
   self.end_headers();self.wfile.write(data)
  def valid_host(self):
   hosts={f'127.0.0.1:{self.server.server_port}'}
   if forwarded_origin:
    external=forwarded_origin.removeprefix('https://')
    hosts.update({
        external,
        external+':443',
        f'localhost:{self.server.server_port}',
        'localhost',
        '127.0.0.1'
    })
   return self.headers.get('Host','').lower() in hosts
  def do_GET(self):
   if not self.valid_host() or self.path.partition('?')[0]!='/':
    print('GET denied | host=',repr(self.headers.get('Host')),'| path=',repr(self.path.partition('?')[0]),flush=True)
    return self.send(404,{'error':'not found'})
   cookie=None;session=''
   if private_demo_password is not None:
    session=self.session_token()
    try:auth.resolve(session,touch=False)
    except AuthDenied:
     session,_=auth.login('polgarmester',private_demo_password)
     cookie='citizen_session='+session+'; HttpOnly; SameSite=Strict; Path=/'
   self.send(200,(ROOT/'work_ui.html').read_text().replace('__LOCAL_TOKEN__',token).replace('__DEMO_SESSION__',session or '').replace('__AUTH_MODE__','true' if auth else 'false').replace('__HOSPITALITY_EXPERIMENT__','true' if experimental_hospitality else 'false').encode(),'text/html; charset=utf-8',cookie=cookie)
  def session_token(self):
   if private_demo_password is not None and self.headers.get('X-Citizen-Demo-Session'):
    return self.headers['X-Citizen-Demo-Session']
   try:
    cookies=SimpleCookie();cookies.load(self.headers.get('Cookie',''));return cookies['citizen_session'].value if 'citizen_session' in cookies else None
   except Exception:return None
  def do_POST(self):
   if not self.valid_host() or self.path!='/api' or self.headers.get('X-Citizen-Token')!=token:return self.send(403,{'error':'local access denied'})
   allowed_origins=(forwarded_origin,) if forwarded_origin else (None,f'http://127.0.0.1:{self.server.server_port}')
   request_origin=self.headers.get('Origin')
   if request_origin not in allowed_origins:
    demo_header=self.headers.get('X-Citizen-Demo-Session')
    site=self.headers.get('Sec-Fetch-Site')
    local_origins=(None,f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}')
    proxy_ok=private_demo_password is not None and request_origin in local_origins and site in (None,'same-origin') and bool(demo_header)
    if proxy_ok:
     try:auth.resolve(demo_header,touch=False)
     except AuthDenied:proxy_ok=False
    if not proxy_ok:
     print('ORIGIN DENIED | received=',repr(request_origin),'| expected=',repr(forwarded_origin),'| fetch-site=',repr(site),flush=True)
     return self.send(403,{'error':'origin denied'})
   try:
    n=int(self.headers.get('Content-Length','0'))
    if not 0<n<=23_000_000:raise Rejected('request size')
    b=json.loads(self.rfile.read(n));action=b['action'];now=clock()
    if auth:
     if action=='login':
      session,identity=auth.login(b.get('username'),b.get('password'));auth.logout(self.session_token());return self.send(200,identity,cookie='citizen_session='+session+'; HttpOnly; SameSite=Strict; Path=/')
     if action=='logout':
      auth.logout(self.session_token());return self.send(200,{'logged_out':True},cookie='citizen_session=; Max-Age=0; HttpOnly; SameSite=Strict; Path=/')
     identity=auth.resolve(self.session_token(),touch=action not in ('history','session','memberships','frontline_sites','frontline_state','hospitality_state'));org=identity['org'];actor=identity['actor']
     if action=='session':return self.send(200,identity)
     if action=='memberships':return self.send(200,auth.memberships(identity['username']))
     if action=='switch':return self.send(200,auth.switch(self.session_token(),b.get('target_org')))
     if b.get('org',org)!=org or b.get('actor',actor)!=actor:return self.send(403,{'error':'identity mismatch'})
    else:org=b['org'];actor=b['actor']
    if org not in ORGS or (not auth and actor not in ACTORS):raise Rejected('demo scope')
    if action.startswith('hospitality_'):
     if not auth:raise Rejected('authentication required')
     if not experimental_hospitality:raise Rejected('manual hospitality experiment parked; live integration required')
     if action=='hospitality_state':return self.send(200,w.hospitality.report(org,actor,b['site'],now))
     if action=='hospitality_record':return self.send(200,w.hospitality.record(org,actor,b['site'],b['request'],b['operation'],b['args'],now))
     raise Rejected('unknown hospitality action')
    if action.startswith('frontline_'):
     if not frontline:raise Rejected('authentication required')
     if action=='frontline_sites':return self.send(200,frontline.sites(org,actor))
     if action=='frontline_state':return self.send(200,frontline.state(org,actor,b['site'],now))
     if action=='frontline_pin_batch':return self.send(200,frontline.pin_batch(org,actor,b['site'],b['request'],b['operation'],b['args'],b.get('pin'),now))
     if action=='frontline_pin':return self.send(200,frontline.pin_transfer(org,actor,b['site'],b['request'],b['operation'],b['args'],b.get('pin'),now))
     if action=='frontline_record':return self.send(200,frontline.record(org,actor,b['site'],b['request'],b['operation'],b['args'],now))
     raise Rejected('unknown frontline action')
    if action=='history':
     result={'tasks':w.history(org,actor),'watches':w.watches(org,actor)+w.events.list(org,actor),'examples':EXAMPLES+('Készíts teljes működési jelentést és intézkedési tervet 2026-11','2026-11: elemezd a kiadásokat és ellenőrizd a vagyonvédelmi szerződéseket','Mutasd a városi kapacitásokat','Szimuláld a városi létesítmények költségvetési változását 2026-11','Készíts városvezetői döntési jelentést 2026-11','Dolgozd fel a létesítményi adatforrásokat 2026-11',),'reviews':[]}
     for t in result['tasks']:
      if not t['result'] and t['id'] in worker.errors:t['worker_error']=worker.errors[t['id']]
     if (auth and identity['role']=='reviewer') or (not auth and actor=='r'):
      result['reviews']=[t for r in w.db.execute("SELECT id FROM work_tasks WHERE org=? AND json_extract(body,'$.intent') IN ('strategy','mission') AND (json_type(body,'$.goals') IS NULL OR EXISTS (SELECT 1 FROM json_each(body,'$.goals') WHERE value='strategy')) ORDER BY rowid DESC LIMIT 50",(org,)) if (t:=w.inspect(org,actor,r[0]))['result'] and t['result']['status']=='awaiting_review']
    elif action=='submit':
     files=[{'name':f['name'],'period':f['period'],'raw':base64.b64decode(f['base64'],validate=True)} for f in b.get('files',[])]
     a=DEMO_ASSUMPTIONS if b.get('demo_assumptions') is True else None
     tid=w.submit(org,actor,b['text'],now,files=files,assumptions=a,parent=b.get('parent'),request=b.get('request'))
     if w._task(org,actor,tid)[1]['intent']!='mission':w.run(org,actor,tid,now)
     result=w.inspect(org,actor,tid)
    elif action=='thread':result=w.thread(org,actor,b['id'])
    elif action=='resume':
     w.missions.advance(org,actor,b['id'],now) if w._task(org,actor,b['id'])[1]['intent']=='mission' else w.run(org,actor,b['id'],now);result=w.inspect(org,actor,b['id'])
    elif action=='approve':result={'incident':w.approve(org,actor,b['id'],now)}
    elif action=='watch':result={'id':w.watch(org,actor,b['text'],b['interval'],now)}
    elif action=='event_watch':result={'id':w.events.create(org,actor,b['text'],now)}
    elif action=='event_mission':result={'id':w.events.create_mission(org,actor,b['text'],now,assumptions=DEMO_ASSUMPTIONS if b.get('demo_assumptions') is True else None)}
    elif action=='stop_event':w.events.stop(org,actor,b['id'],now);result={'stopped':True}
    elif action=='stop':w.stop(org,actor,b['id'],now);result={'stopped':True}
    else:raise Rejected('unknown action')
    self.send(200,result)
   except AuthThrottled as e:self.send(429,{'error':str(e)})
   except AuthDenied as e:self.send(401,{'error':str(e)})
   except (Rejected,ValueError,TypeError,KeyError,AssertionError) as e:self.send(400,{'error':str(e) or 'invalid input'})
   except Exception as e:print('Internal error:',type(e).__name__);self.send(500,{'error':'internal error; inspect local console'})
 return Server(('127.0.0.1',port),H),w

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--db',default='citizen_work_demo.sqlite');p.add_argument('--port',type=int,default=8765);p.add_argument('--open',action='store_true');p.add_argument('--llm-port',type=int);p.add_argument('--llm-model',default='local');a=p.parse_args();from local_language import LocalLanguage;adapter=LocalLanguage(a.llm_port,a.llm_model) if a.llm_port else None;srv,w=build_server(a.db,a.port,adapter);url=f'http://127.0.0.1:{srv.server_port}';print('Synthetic local demo:',url,flush=True)
 if a.open:webbrowser.open(url)
 try:srv.serve_forever(poll_interval=1)
 except KeyboardInterrupt:pass
 finally:srv.server_close();w.db.close()
