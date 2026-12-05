"""Authenticated loopback prototype. Synthetic demo data, no production deployment."""
import argparse,getpass,webbrowser,time
from pathlib import Path
from citizen import Rejected
from local_auth import LocalAuth
from work_demo import build_server,open_demo,ORGS,SECURE_ACTORS
from local_language import LocalLanguage

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='citizen_work_secure.sqlite');sub=p.add_subparsers(dest='command',required=True)
 a=sub.add_parser('create');a.add_argument('username');a.add_argument('org',choices=ORGS);a.add_argument('actor',choices=SECURE_ACTORS)
 a=sub.add_parser('reset');a.add_argument('username')
 a=sub.add_parser('disable');a.add_argument('username')
 a=sub.add_parser('grant');a.add_argument('username');a.add_argument('org',choices=ORGS);a.add_argument('actor',choices=SECURE_ACTORS);a.add_argument('--expires-utc',type=int,help='absolute Unix seconds, UTC')
 a=sub.add_parser('revoke');a.add_argument('username');a.add_argument('org',choices=ORGS)
 a=sub.add_parser('memberships');a.add_argument('username')
 for command in ('pin-set','pin-revoke'):
  a=sub.add_parser(command);a.add_argument('org',choices=ORGS);a.add_argument('actor',choices=SECURE_ACTORS)
 for command in ('key-policy-enable','key-grant','key-revoke'):
  a=sub.add_parser(command);a.add_argument('org',choices=ORGS);a.add_argument('site')
  if command!='key-policy-enable':a.add_argument('asset');a.add_argument('actor',choices=SECURE_ACTORS)
  if command=='key-grant':a.add_argument('--expires-utc-minute',type=int)
 a=sub.add_parser('serve');a.add_argument('--port',type=int,default=8765);a.add_argument('--open',action='store_true');a.add_argument('--llm-port',type=int);a.add_argument('--llm-model',default='local');a.add_argument('--experimental-hospitality',action='store_true')
 args=p.parse_args()
 if args.command=='serve':
  adapter=LocalLanguage(args.llm_port,args.llm_model) if args.llm_port else None
  srv,w=build_server(args.db,args.port,adapter,authenticated=True,experimental_hospitality=args.experimental_hospitality);url=f'http://127.0.0.1:{srv.server_port}';print('Authenticated synthetic local prototype:',url,flush=True)
  if args.open:webbrowser.open(url)
  try:srv.serve_forever(poll_interval=1)
  except KeyboardInterrupt:pass
  finally:srv.server_close();w.db.close()
 else:
  w=open_demo(args.db);auth=LocalAuth(w)
  try:
   if args.command in ('pin-set','pin-revoke'):
    from key_pin import KeyPIN
    pins=KeyPIN(auth)
    if args.command=='pin-set':
     pin=getpass.getpass('Key PIN (4 digits): ')
     if pin!=getpass.getpass('Repeat PIN: '):raise Rejected('PINs differ')
     pins.set(args.org,args.actor,pin)
    else:pins.revoke(args.org,args.actor)
   elif args.command in ('key-policy-enable','key-grant','key-revoke'):
    policy=w.u.security_ops.key_policy;now=int(time.time()//60)
    if args.command=='key-policy-enable':policy.enable(args.org,args.site,now)
    elif args.command=='key-grant':
     auth.authorize_principal(args.org,args.actor);policy.grant(args.org,args.site,args.asset,args.actor,now,args.expires_utc_minute)
    else:policy.revoke(args.org,args.site,args.asset,args.actor,now)
   elif args.command=='disable':auth.disable(args.username)
   elif args.command=='grant':auth.grant(args.username,args.org,args.actor,args.expires_utc)
   elif args.command=='revoke':auth.revoke(args.username,args.org)
   elif args.command=='memberships':
    for m in auth.memberships(args.username):print(m['org'],m['actor'],m['role'])
   else:
    password=getpass.getpass('Password: ')
    if password!=getpass.getpass('Repeat password: '):raise Rejected('passwords differ')
    if args.command=='create':auth.provision(args.username,args.org,args.actor,password)
    else:auth.reset(args.username,password)
   print('Account administration completed.')
  except Rejected as e:p.exit(1,str(e)+'\n')
  finally:w.db.close()
if __name__=='__main__':main()
