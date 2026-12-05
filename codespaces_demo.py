"""Private synthetic Codespaces preview. No production deployment."""
import argparse, getpass, os, re, secrets, time
from pathlib import Path
from work_demo import build_server, open_demo, ORGS
from local_auth import LocalAuth
from local_language import LocalLanguage
from native_tools import NativeTools
from site_intelligence import UNITS

ROOT=Path(__file__).resolve().parent
DB=ROOT/'.demo'/'citizen_preview.sqlite'
PERIOD='2026-11'

def seed(path, password):
    if path.exists(): raise SystemExit('Existing demo database retained; no reset.')
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    w=open_demo(path)
    try:
        auth=LocalAuth(w)
        auth.provision('polgarmester','dispatch','d',password)
        for org in ORGS:
            if org!='dispatch': auth.grant('polgarmester',org,'d')
        now=int(time.time()//60)
        sites=sorted(w.sites.sites)
        exports=path.parent/'exports';exports.mkdir(exist_ok=True)
        for org in ('tourism','maintenance'):
            rows=['org;site;period;metric;unit;value']
            for i,(o,site) in enumerate(sites):
                if o!=org: continue
                for metric,value in {'operating_budget':10000+i*1000,'operating_cost':9000+i*1500,'security_required':60,'security_verified':50}.items():
                    rows.append(f'{org};{site};{PERIOD};{metric};{UNITS[metric]};{value}')
            raw=('\n'.join(rows)+'\n').encode()
            (exports/f'{org}.csv').write_bytes(raw)
            w.sites.ingest_portfolio(org,'c',[(PERIOD,raw)],now)
        assert w.k.verify()
        print(f'SYNTHETIC_SEED PASS | sites={len(sites)} | accounts=1 | ledger=PASS',flush=True)
    finally: w.db.close()

def origin(port):
    name=os.environ.get('CODESPACE_NAME','')
    domain=os.environ.get('GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN','app.github.dev')
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,100}',name) or domain!='app.github.dev':
        raise SystemExit('Expected standard GitHub Codespaces environment; no external access enabled.')
    return f'https://{name}-{port}.{domain}'

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['init','serve']);p.add_argument('--port',type=int,default=8765);p.add_argument('--llm-port',type=int);p.add_argument('--llm-model',default='local');a=p.parse_args()
    url=origin(a.port)
    demo_password=secrets.token_urlsafe(32)
    if not DB.exists():
        seed(DB,demo_password)
    else:
        w=open_demo(DB)
        try: LocalAuth(w).reset('polgarmester',demo_password)
        finally: w.db.close()
    if a.command=='init':return
    adapter=NativeTools(a.llm_port,a.llm_model,timeout=30,demo_period=PERIOD) if a.llm_port else None
    srv,w=build_server(DB,a.port,adapter,authenticated=True,forwarded_origin=url,private_demo_password=demo_password)
    print('CITIZEN | PRIVATE SYNTHETIC DEMO',flush=True)
    print('Forwarded URL:',url,flush=True)
    print('Account: polgarmester | LLM:', 'configured (not validated)' if adapter else 'OFF',flush=True)
    print('Keep port visibility PRIVATE. Ctrl+C stops Work and Dot.',flush=True)
    try:srv.serve_forever(poll_interval=1)
    except KeyboardInterrupt:pass
    finally:srv.server_close();w.db.close()
if __name__=='__main__':main()
