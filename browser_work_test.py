"""Optional real Chromium end-to-end demo check; requires Playwright + Chromium."""
import subprocess,sys,tempfile,json,time
from pathlib import Path
from playwright.sync_api import sync_playwright

def run():
 out={};root=Path(__file__).parent
 with tempfile.TemporaryDirectory() as d:
  server=subprocess.Popen([sys.executable,'work_demo.py','--db',str(Path(d)/'browser.db'),'--port','0'],cwd=root,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
  try:
   url=server.stdout.readline().strip().split()[-1]
   with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox']);page=browser.new_page(viewport={'width':1280,'height':920},accept_downloads=True);errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto(url);page.get_by_role('button',name='Elemezd 2026-11 havi működését',exact=True).click();page.locator('#send').click();page.get_by_text('Működési jelentés · 2026-11',exact=True).wait_for();out['analysis_ui']=True
    with page.expect_download() as download:page.get_by_role('button',name='Jelentés letöltése · JSON').click()
    saved=json.loads(Path(download.value.path()).read_text());assert saved['result']['status']=='complete';out['report_download']=True
    page.get_by_role('button',name='Készíts intézkedési tervet 2026-11',exact=True).click();page.locator('#scenario').check();page.locator('#send').click();page.get_by_text('Jóváhagyásra vár',exact=True).wait_for();out['strategy_ui']=True
    page.screenshot(path=str(root/'work_desktop.png'),full_page=True)
    page.locator('#actor').select_option('r');page.get_by_role('button',name='Ellenőrzés · Készíts intézkedési tervet 2026-11',exact=True).click();page.get_by_role('button',name='Ellenőrzési feladat jóváhagyása').click();page.get_by_text('Jóváhagyott ellenőrzési feladat elindítva',exact=True).wait_for();out['review_ui']=True
    page.locator('#actor').select_option('c');page.get_by_role('button',name='Mutasd a feladatokat',exact=True).click();page.locator('#watch').click();page.get_by_text('1 percenként',exact=True).wait_for();out['watch_ui']=True
    page.get_by_role('button',name='Leállítás',exact=True).click();page.get_by_text('Leállítva',exact=True).wait_for();out['stop_ui']=True
    page.locator('#org').select_option('public_safety');page.get_by_role('button',name='Mutasd a feladatokat',exact=True).click();page.locator('#send').click();page.get_by_text('municipal_review · queued',exact=True).wait_for();out['municipal_ui']=True
    page.locator('#org').select_option('maintenance');page.get_by_role('button',name='Mutasd a feladatokat',exact=True).click();page.locator('#send').click();page.get_by_text('security_maintenance · queued',exact=True).wait_for();out['security_bridge_ui']=True
    page.set_viewport_size({'width':393,'height':852});page.locator('#org').select_option('tourism');page.get_by_role('button',name='Elemezd 2026-11 havi működését',exact=True).first.click();page.locator('#send').click();page.get_by_text('Működési jelentés · 2026-11',exact=True).wait_for();page.screenshot(path=str(root/'work_mobile.png'),full_page=True);assert page.evaluate('document.documentElement.scrollWidth <= innerWidth');out['mobile_no_overflow']=True
    assert not errors,errors;out['javascript_errors']=len(errors);browser.close()
  finally:server.terminate();server.wait(timeout=10)
 return out
if __name__=='__main__':print(json.dumps(run(),indent=2))
