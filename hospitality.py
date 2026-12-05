"""Synthetic reception/cash reconciliation, same append-only Citizen event ledger.
No fiscal receipt issuance, card processing, personal guest records or statutory reporting.
"""
from datetime import datetime, date, timezone
from zoneinfo import ZoneInfo
import json,re
from citizen import digest, Rejected
from analyst import require

SITES=('bath','camp')
TARIFFS={'adult':3000,'child':1800} # explicitly synthetic HUF
PITCHES=('P01','P02','P03'); NIGHT=6000
REGISTERS={'bath':('main','second'),'camp':('main','second')}

def ident(x):
 require(isinstance(x,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,80}',x),'invalid identifier');return x

def money(x,zero=False):
 require(type(x) is int and (0 if zero else 1)<=x<=100_000_000,'invalid HUF amount');return x

def signed_money(x):
 require(type(x) is int and -100_000_000<=x<=100_000_000,'invalid signed HUF amount');return x

def day(x):
 require(isinstance(x,str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}',x),'invalid date')
 try:return date.fromisoformat(x)
 except ValueError as e:raise Rejected('invalid date') from e

def today(now):return datetime.fromtimestamp(now*60,timezone.utc).astimezone(ZoneInfo('Europe/Budapest')).date()

def payment_parts(value):return value if isinstance(value,list) else [value]

def fields(a,*names):require(isinstance(a,dict) and set(a)==set(names),'operation fields')

class Hospitality:
 def __init__(self,w):self.w=w;self.db=w.db;self.k=w.k
 def scope(self,org,actor,site,write=False):
  require(org=='tourism' and site in SITES and (org,site) in self.w.sites.sites,'hospitality scope denied')
  self.w.u._role(org,actor,{'coordinator'} if write else {'coordinator','reviewer','director'})
  guard=getattr(self.w,'principal_guard',None)
  if guard:guard(org,actor)
 def _state(self,org,now):
  require(self.k.verify(),'event integrity');s={k:{'shifts':{},'sales':{}} for k in SITES};refs=set();last=0
  for r in self.db.execute("SELECT request,body,hash FROM events WHERE org=? AND request LIKE 'hospitality:%' ORDER BY seq",(org,)):
   b=json.loads(r['body']);require(b['kind']=='hospitality' and b['at']>=last,'hospitality event integrity');last=b['at']
   if b['at']>now:continue
   d=s[b['site']];p=b['result'];op=b['op']
   if op=='open':d['shifts'][p['id']]=dict(p,register=p.get('register','main'),expected=p['opening'],cash=0,card=0,status='open')
   elif op=='close':d['shifts'][p['id']].update(p,status='closed')
   elif op=='review_close':d['shifts'][p['id']]['review']=p
   elif op in ('ticket','book'):d['sales'][p['id']]=dict(p,paid=0,payments=[],**({'admitted':0,'exited':0} if op=='ticket' else {}))
   elif op in ('checkin','checkout','cancel','extend','admit','exit'):d['sales'][p['id']].update(p)
   if 'payment' in p:
    for pay in payment_parts(p['payment']):
     refs.add(pay['ref']);shift=d['shifts'][pay['shift']];shift[pay['method']]+=pay['amount'];shift['expected']+=pay['amount'] if pay['method']=='cash' else 0
     sale=d['sales'][p['id']];sale['paid']+=pay['amount'];sale['payments'].append(dict(pay,event=r['hash'],recorded_at=b['at']))
   if op=='refund_approve':d['sales'][p['id']]['refund_approval']=p
   if op=='refund':d['sales'][p['id']].update(status='refunded',refund=p)
   if op in ('open','close','review_close'):d['shifts'][p['id']]['last_event']=r['hash']
   else:d['sales'][p['id']]['last_event']=r['hash']
  return s,refs,last
 def _shift(self,d,actor,id):
  x=d['shifts'].get(ident(id));require(x and x['status']=='open' and x['actor']==actor,'open own shift required');return x
 def _sale(self,d,id):
  x=d['sales'].get(ident(id));require(x is not None,'unknown transaction');return x
 def _pay(self,d,actor,a,amount,refs,sign=1):
  parts=payment_parts(a);require(1<=len(parts)<=2,'payment parts');used=set();methods=set();shifts=set();out=[]
  for part in parts:
   fields(part,'shift','method','ref','amount');self._shift(d,actor,part['shift']);method=part['method'];require(method in ('cash','card') and method not in methods,'payment method');ref=ident(part['ref']);require(ref not in refs and ref not in used,'duplicate payment reference');used.add(ref);methods.add(method);shifts.add(part['shift']);out.append(dict(part,amount=sign*money(part['amount'])))
  require(len(shifts)==1 and sum(abs(p['amount']) for p in out)==amount,'payment amount mismatch or mixed drawers');return out if isinstance(a,list) else out[0]
 def _free(self,d,pitch,start,end,exclude=None):
  require(pitch in PITCHES,'unknown pitch');require(day(start)<day(end) and (day(end)-day(start)).days<=90,'invalid stay range')
  for id,x in d['sales'].items():
   if id!=exclude and x.get('pitch')==pitch and x['status'] in ('reserved','checked_in'):
    require(not (day(start)<day(x['end']) and day(x['start'])<day(end)),'pitch unavailable')
 def record(self,org,actor,site,request,op,a,now):
  self.scope(org,actor,site,write=op not in ('review_close','refund_approve'));self.w.u._time(now)
  if op in ('review_close','refund_approve'):self.w.u._role(org,actor,{'reviewer'})
  ident(request);require(isinstance(a,dict),'operation fields');key='hospitality:'+digest([actor,request]);signature=digest([site,op,a])
  with self.db:
   self.db.execute('BEGIN IMMEDIATE');s,refs,last=self._state(org,now);require(now>=last,'hospitality clock');d=s[site]
   old=self.db.execute('SELECT body,hash FROM events WHERE org=? AND request=?',(org,key)).fetchone()
   if old:
    b=json.loads(old['body']);require(b['signature']==signature,'request collision');return {**b['result'],'event':old['hash']}
   if op=='open':
    if 'register' in a:fields(a,'id','opening','register')
    else:fields(a,'id','opening')
    id=ident(a['id']);register=a.get('register','main');require(register in REGISTERS[site],'unknown register');require(id not in d['shifts'] and not any(x['status']=='open' and (x['register']==register or x['actor']==actor) for x in d['shifts'].values()),'shift already open or reused');p={'id':id,'actor':actor,'opening':money(a['opening'],True),'at':now}
    if 'register' in a:p['register']=register
   elif op=='close':
    fields(a,'id','counted','card_total');x=self._shift(d,actor,a['id']);counted=money(a['counted'],True);card=signed_money(a['card_total']);p={'id':x['id'],'counted':counted,'card_total':card,'cash_delta':counted-x['expected'],'card_delta':card-x['card'],'closed_at':now,'closed_by':actor}
   elif op=='review_close':
    fields(a,'id','reason');x=d['shifts'].get(ident(a['id']));require(x and x['status']=='closed' and 'review' not in x and x['closed_by']!=actor,'independent closed shift required');require(isinstance(a['reason'],str) and 1<=len(a['reason'].strip())<=300,'review reason');p={'id':x['id'],'reason':a['reason'],'reviewer':actor,'at':now}
   elif op=='ticket':
    require(site=='bath','bath only');fields(a,'id','category','quantity','payment');id=ident(a['id']);require(id not in d['sales'] and a['category'] in TARIFFS and type(a['quantity']) is int and 1<=a['quantity']<=100,'ticket input');total=TARIFFS[a['category']]*a['quantity'];p={'id':id,'category':a['category'],'quantity':a['quantity'],'total':total,'status':'sold','at':now,'payment':self._pay(d,actor,a['payment'],total,refs)}
   elif op in ('admit','exit'):
    fields(a,'id','quantity');x=self._sale(d,a['id']);require(site=='bath' and x['status']=='sold' and type(a['quantity']) is int and a['quantity']>0,'ticket admission input');q=a['quantity']
    if op=='admit':
     require(today(x['at'])==today(now) and 'refund_approval' not in x and x['admitted']+q<=x['quantity'],'ticket not valid or exhausted');p={'id':x['id'],'admitted':x['admitted']+q}
    else:
     require(x['exited']+q<=x['admitted'],'exit exceeds recorded admissions');p={'id':x['id'],'exited':x['exited']+q}
   elif op=='book':
    require(site=='camp','camp only');fields(a,'id','pitch','start','end','guests');id=ident(a['id']);require(id not in d['sales'] and type(a['guests']) is int and 1<=a['guests']<=4,'booking input');self._free(d,a['pitch'],a['start'],a['end']);require(day(a['start'])>=today(now),'past arrival');p={**a,'total':(day(a['end'])-day(a['start'])).days*NIGHT,'status':'reserved','at':now}
   elif op=='checkin':
    fields(a,'id');x=self._sale(d,a['id']);require(site=='camp' and x['status']=='reserved' and day(x['start'])<=today(now)<day(x['end']),'arrival outside reservation');require(not any(y['status']=='checked_in' and y['pitch']==x['pitch'] for y in d['sales'].values()),'pitch still occupied');p={'id':x['id'],'status':'checked_in','checked_in_at':now}
   elif op=='extend':
    fields(a,'id','end');x=self._sale(d,a['id']);require(site=='camp' and x['status'] in ('reserved','checked_in') and day(a['end'])>day(x['end']),'invalid extension');self._free(d,x['pitch'],x['start'],a['end'],x['id']);p={'id':x['id'],'end':a['end'],'total':(day(a['end'])-day(x['start'])).days*NIGHT}
   elif op=='pay':
    fields(a,'id','payment');x=self._sale(d,a['id']);require(site=='camp' and x['status'] in ('reserved','checked_in','checked_out'),'stay payment scope');parts=payment_parts(a['payment']);require(1<=len(parts)<=2 and all(isinstance(v,dict) for v in parts),'payment parts');amount=sum(money(v.get('amount')) for v in parts);require(0<amount<=x['total']-x['paid'],'overpayment');p={'id':x['id'],'payment':self._pay(d,actor,a['payment'],amount,refs)}
   elif op=='checkout':
    fields(a,'id');x=self._sale(d,a['id']);require(site=='camp' and x['status']=='checked_in','check-out requires recorded arrival');p={'id':x['id'],'status':'checked_out','checked_out_at':now}
   elif op=='cancel':
    fields(a,'id','reason');x=self._sale(d,a['id']);require(site=='camp' and x['status']=='reserved' and x['paid']==0,'only unpaid reservation cancellation');require(isinstance(a['reason'],str) and 1<=len(a['reason'].strip())<=300,'cancellation reason');p={'id':x['id'],'status':'cancelled','reason':a['reason']}
   elif op=='refund_approve':
    fields(a,'id','reason');x=self._sale(d,a['id']);require(site=='bath' and x['status']=='sold' and x['admitted']==0 and 'refund_approval' not in x,'refund scope');require(isinstance(a['reason'],str) and 1<=len(a['reason'].strip())<=300,'refund reason');p={'id':x['id'],'reason':a['reason'],'reviewer':actor,'amount':x['total'],'at':now}
   elif op=='refund':
    fields(a,'id','payment');x=self._sale(d,a['id']);require(site=='bath' and x['status']=='sold' and x.get('refund_approval') and x['refund_approval']['reviewer']!=actor,'independent refund approval required');pay=self._pay(d,actor,a['payment'],x['total'],refs,-1);parts=payment_parts(pay);original={m:sum(v['amount'] for v in x['payments'] if v['method']==m) for m in ('cash','card')};require(all(sum(-v['amount'] for v in parts if v['method']==m)==original[m] for m in original),'original tender required');shift=d['shifts'][parts[0]['shift']];require(shift['expected']>=original['cash'],'insufficient recorded drawer cash');p={'id':x['id'],'payment':pay}
   else:raise Rejected('unknown hospitality operation')
   h=self.k._append(org,key,{'kind':'hospitality','site':site,'actor':actor,'op':op,'at':now,'signature':signature,'result':p});return {**p,'event':h}
 def _daily(self,org,site,now,sales,shifts):
  target=today(now);daily={'date':target.isoformat(),'cash_huf':0,'card_huf':0,'gross_payments_huf':0,'refunds_huf':0,'tickets_sold':0,'admissions':0,'exits':0,'arrivals':0,'departures':0,'closed_shifts':0,'cash_variance_huf':0,'card_variance_huf':0,'cash_shortage_huf':0,'cash_surplus_huf':0,'card_shortage_huf':0,'card_surplus_huf':0,'variance_shifts':0}
  prior={}
  for r in self.db.execute("SELECT body FROM events WHERE org=? AND request LIKE 'hospitality:%' ORDER BY seq",(org,)):
   b=json.loads(r['body']);p=b['result'];op=b['op']
   if b['site']!=site or b['at']>now:continue
   is_day=today(b['at'])==target
   if op in ('admit','exit'):
    field='admitted' if op=='admit' else 'exited';key=(p['id'],field);delta=p[field]-prior.get(key,0);prior[key]=p[field]
    if is_day:daily['admissions' if op=='admit' else 'exits']+=delta
   if not is_day:continue
   if op=='ticket':daily['tickets_sold']+=p['quantity']
   if op=='checkin':daily['arrivals']+=1
   if op=='checkout':daily['departures']+=1
   if op=='close':
    daily['closed_shifts']+=1;daily['variance_shifts']+=bool(p['cash_delta'] or p['card_delta'])
    for method in ('cash','card'):
     delta=p[method+'_delta'];daily[method+'_variance_huf']+=delta;daily[method+'_shortage_huf']+=max(-delta,0);daily[method+'_surplus_huf']+=max(delta,0)
   for pay in payment_parts(p['payment']) if 'payment' in p else []:
    amount=pay['amount'];daily[pay['method']+'_huf']+=amount;daily['gross_payments_huf']+=max(amount,0);daily['refunds_huf']+=max(-amount,0)
  daily['net_payments_huf']=daily['cash_huf']+daily['card_huf'];daily['open_drawers']=sum(x['status']=='open' for x in shifts)
  daily['occupied_pitches']=sum(x['status']=='checked_in' for x in sales) if site=='camp' else None
  daily['pitch_capacity']=len(PITCHES) if site=='camp' else None
  return daily
 def report(self,org,actor,site,now):
  self.scope(org,actor,site);self.w.u._time(now);s,_,_=self._state(org,now);d=s[site];sales=list(d['sales'].values());shifts=list(d['shifts'].values())
  return {'site':site,'as_of':now,'daily':self._daily(org,site,now,sales,shifts),'registers':list(REGISTERS[site]),'synthetic_tariffs':True,'tariffs':TARIFFS if site=='bath' else {'pitch_night':NIGHT},'pitches':list(PITCHES) if site=='camp' else [],'shifts':shifts,'transactions':sales,'net_recorded_payments_huf':sum(x['paid'] for x in sales),'unsettled_huf':sum(x['total']-x['paid'] for x in sales if x['status'] in ('reserved','checked_in','checked_out')),'departed_unpaid_huf':sum(x['total']-x['paid'] for x in sales if x['status']=='checked_out'),'recorded_inside_count':sum(x.get('admitted',0)-x.get('exited',0) for x in sales),'unreviewed_variances':[x['id'] for x in shifts if x['status']=='closed' and (x['cash_delta'] or x['card_delta']) and 'review' not in x],'overdue_stays':[x['id'] for x in sales if site=='camp' and x['status']=='checked_in' and day(x['end'])<=today(now)],'no_shows':[x['id'] for x in sales if site=='camp' and x['status']=='reserved' and day(x['start'])<today(now)],'external_fiscal_and_payment_system_required':True}
