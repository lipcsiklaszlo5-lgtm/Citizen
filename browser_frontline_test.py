"""Optional real-browser integration; synthetic data, Playwright + Chromium."""
import tempfile,subprocess,sys,json,time,datetime
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from work_demo import open_demo
from local_auth import LocalAuth
PW='synthetic-long-password';ORG='security_provider'
def run():
 out={};root=Path(__file__).parent
 with tempfile.TemporaryDirectory() as d:
  path=Path(d)/'db';w=open_demo(path);a=LocalAuth(w)
  for actor in ('g1','g2','holder','c'):a.provision('user-'+actor,ORG,actor,PW)
  w.db.close();proc=subprocess.Popen([sys.executable,'work_secure.py','--db',str(path),'serve','--port','0'],cwd=root,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
  try:
   url=proc.stdout.readline().strip().split()[-1];errors=[]
   with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--disable-gpu'],timeout=8000)
    def login(actor):
     page=browser.new_page(viewport={'width':393,'height':852});page.set_default_timeout(6500);page.on('pageerror',lambda e:errors.append(str(e)));page.goto(url);page.locator('#username').fill('user-'+actor);page.locator('#password').fill(PW);page.get_by_role('button',name='Bejelentkezés',exact=True).click();page.locator('#frontline').wait_for(state='visible');return page
    guard=login('g1');holder=login('holder');incoming=login('g2');coord=login('c')
    guard.get_by_role('button',name='Érkezés rögzítése',exact=True).click();guard.get_by_label('Látogatás azonosítója').fill('visit-1');guard.get_by_label('Hivatkozási azonosító (nem személyes adat)').fill('ref-1');guard.get_by_label('Határidő (ISO idő, UTC vagy időzónaeltolás)').fill((datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(hours=1)).strftime('%Y-%m-%dT%H:%MZ'))
    # Simulate lost response AFTER the server commits; the retry must preserve request ID.
    sent=[]
    def intercept(route):
     data=route.request.post_data_json
     if data.get('action')=='frontline_record' and data.get('operation')=='arrive':
      sent.append(data['request'])
      if len(sent)==1:
       response=route.fetch();assert response.status==200;route.abort();return
     route.continue_()
    guard.route('**/api',intercept);guard.get_by_role('button',name='Rögzítés',exact=True).click();expect(guard.get_by_role('button',name='Azonos kérés újrapróbálása')).to_be_visible();expect(guard.locator('#status')).to_have_class('error');guard.get_by_role('button',name='Azonos kérés újrapróbálása').click();expect(guard.locator('#frontline')).to_contain_text('1 nyitott látogatás');assert len(sent)==2 and sent[0]==sent[1];out['lost_response_same_request']=True;guard.unroute('**/api',intercept)
    guard.get_by_role('button',name='Kulcskiadás kezdeményezése',exact=True).click();guard.get_by_label('Kulcs',exact=True).select_option('demo-key');guard.get_by_label('Átvevő',exact=True).select_option('holder');guard.get_by_role('button',name='Rögzítés',exact=True).click();expect(guard.locator('#status')).to_contain_text('visszaigazolására vár');holder.get_by_role('button',name='Frissítés',exact=True).click();holder.get_by_role('button',name='Kulcsátadás visszaigazolása · demo-key · kiadás',exact=True).click();holder.get_by_role('button',name='Rögzítés',exact=True).click();expect(holder.locator('#status')).to_contain_text('Rögzítés visszaigazolva');out['independent_key_confirmation']=True
    guard.get_by_role('button',name='Szolgálatátadás kezdeményezése',exact=True).click();guard.get_by_label('Váltóőr').select_option('g2');guard.get_by_role('button',name='Rögzítés',exact=True).click();expect(guard.locator('#status')).to_contain_text('visszaigazolására vár');incoming.get_by_role('button',name='Frissítés',exact=True).click();incoming.get_by_role('button',name='Szolgálat átvétele · g1',exact=True).click();incoming.get_by_role('button',name='Rögzítés',exact=True).click();expect(incoming.locator('#frontline')).to_contain_text('Szolgálatban');incoming.get_by_role('button',name='Távozás rögzítése',exact=True).click();incoming.get_by_label('Látogatás azonosítója').select_option('visit-1');incoming.get_by_role('button',name='Rögzítés',exact=True).click();expect(incoming.locator('#frontline')).to_contain_text('0 nyitott látogatás');out['handover_and_departure']=True
    coord.locator('#task').fill('Ellenőrizd a portaszolgálatot');coord.locator('#send').click();expect(coord.locator('#feed')).to_contain_text('Portaszolgálat');out['coordinator_work_report']=True
    incoming.screenshot(path=str(root/'frontline_mobile.png'),full_page=True);assert incoming.evaluate('document.documentElement.scrollWidth <= innerWidth');out['mobile_no_overflow']=True
    assert not errors,errors;out['javascript_errors']=len(errors);browser.close()
  finally:proc.terminate();proc.communicate(timeout=10)
  w=open_demo(path);out['chain_valid']=w.k.verify();out['receipt_count']=w.db.execute('SELECT count(*) FROM frontline_receipts').fetchone()[0];assert out['chain_valid'] and out['receipt_count']==6;w.db.close()
 return out
if __name__=='__main__':print(json.dumps(run(),indent=2))
