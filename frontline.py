"""Authenticated site-scoped quick actions; atomic audit-bound receipts."""
import json
from citizen import Rejected,canonical,digest
from reception import token,need
from security_transaction import transaction
from key_pin import KeyPIN
FIELDS={'arrive':('visit','reference','due'),'depart':('visit',),'key_issue':('asset','recipient'),'key_return':('asset','recipient'),'key_confirm':('proposal',),'key_due':('asset','revision','due'),'key_missing':('asset','reference'),'key_resolve':('asset','reference'),'handover_propose':('incoming',),'handover_confirm':('proposal',),'shift_due':('revision','due')}
ALLOWED={'guard':{'arrive','depart','key_issue','key_return','key_due','key_missing','handover_propose','handover_confirm'},'recipient':{'key_confirm'},'reviewer':{'key_resolve'},'coordinator':{'shift_due'}}
class Frontline:
    def __init__(self,w,auth):
        self.s=w.u.security_ops;self.r=self.s.reception;self.db=w.db;self.auth=auth;self.pins=KeyPIN(auth)
        self.db.execute('CREATE TABLE IF NOT EXISTS frontline_receipts(org TEXT,actor TEXT,request TEXT,body TEXT,PRIMARY KEY(org,actor,request))');self.db.commit()
    def sites(self,o,a):
        self.auth.authorize_principal(o,a)
        return sorted(s for s in self.s.access.get((o,a),()) if self.db.execute('SELECT 1 FROM sec_shifts WHERE org=? AND site=?',(o,s)).fetchone())
    def scope(self,o,a,s):
        role=self.s.k._actor(o,a);need(role in ALLOWED and s in self.sites(o,a),'frontline site or role denied');self.s._permit(o,a,s,{role});return role
    def _active(self,o,a):
        try:self.auth.authorize_principal(o,a);return True
        except Rejected:return False
    def state(self,o,a,s,t):
        role=self.scope(o,a,s);need(self.s.k.verify(),'audit chain invalid');shift=self.s._shift(o,s)
        d={'site':s,'role':role,'as_of':t,'on_duty':role=='guard' and shift['holder']==a,'actions':sorted(ALLOWED[role])}
        if role!='recipient':d['report']=self.r.report(o,a,s,t)
        if role=='guard':
            d['recipients']=[x for (org,x),sites in sorted(self.s.access.items()) if org==o and s in sites and self.s.k._actor(o,x)=='recipient' and self._active(o,x)]
            d['pin_recipients']=[x for x in d['recipients'] if self.pins.available(o,x)]
            policy=self.s.key_policy.state(o,s)
            d['individual_key_policy']=policy[0]
            d['key_recipients']={k['asset']:[x for x in d['pin_recipients'] if self.s.key_policy.allowed(o,s,k['asset'],x,t,policy)] for k in d['report']['keys']}
            d['key_holders']={r['id']:r['holder'] for r in self.db.execute('SELECT id,holder FROM sec_assets WHERE org=? AND site=?',(o,s)) if r['holder'] is not None}
            d['incoming_guards']=[x for (org,x),sites in sorted(self.s.access.items()) if org==o and x!=a and s in sites and self.s.k._actor(o,x)=='guard' and self._active(o,x)]
            d['handovers']=[dict(x) for x in self.db.execute("SELECT id,outgoing,at FROM sec_handovers WHERE org=? AND site=? AND incoming=? AND state='pending' AND at<=? AND at>=?",(o,s,a,t,t-30)) if self._active(o,x['outgoing'])]
        if role=='recipient':d['proposals']=[dict(x) for x in self.db.execute("SELECT id,asset,actor,target,at FROM sec_proposals WHERE org=? AND site=? AND recipient=? AND state='pending' AND at<=? AND at>=?",(o,s,a,t,t-30)) if self._active(o,x['actor'])]
        return d
    def record(self,o,a,s,request,op,x,t):
        role=self.scope(o,a,s);token(request);need(isinstance(op,str) and op in ALLOWED[role],'frontline operation denied');need(type(x)==dict and set(x)==set(FIELDS[op]),'frontline fields invalid')
        for k,v in x.items():
            if k in ('revision','due'):need(type(v)==int and 0<=v<=253402300799//60,'invalid numeric field')
            else:token(v)
        self.s.u._time(t);fingerprint=digest([s,op,x]);rid=digest([a,request]);key='frontline:'+rid
        with transaction(self.db):
            self.scope(o,a,s);need(self.s.k.verify(),'audit chain invalid')
            old=self.db.execute('SELECT body FROM frontline_receipts WHERE org=? AND actor=? AND request=?',(o,a,request)).fetchone();event=self.db.execute('SELECT body FROM events WHERE org=? AND request=?',(o,key)).fetchone()
            if old:
                b=json.loads(old[0]);need(event is not None and json.loads(event[0])=={'kind':'frontline_receipt','hash':digest(b)},'receipt integrity');need(b['fingerprint']==fingerprint,'request collision');return b
            need(event is None,'receipt missing');self.r._current_clock(o,s,t)
            val=self._execute(o,a,s,rid,op,x,t)
            b={'request':request,'fingerprint':fingerprint,'operation':op,'site':s,'recorded_at':t,'result':val,'status':'recorded'}
            self.db.execute('INSERT INTO frontline_receipts VALUES(?,?,?,?)',(o,a,request,canonical(b)));self.s.k._append(o,key,{'kind':'frontline_receipt','hash':digest(b)});return b
    def pin_transfer(self,o,a,s,request,op,x,pin,t):
        return self._pin_transfer(o,a,s,request,op,x,pin,t,batch=False)
    def pin_batch(self,o,a,s,request,op,x,pin,t):
        return self._pin_transfer(o,a,s,request,op,x,pin,t,batch=True)
    def _pin_transfer(self,o,a,s,request,op,x,pin,t,batch):
        need(self.scope(o,a,s)=='guard','guard required');token(request)
        need(op in ('key_issue','key_return'),'key operation required')
        fields=({'keys'} if batch else {'asset','revision'}) | ({'recipient'} if op=='key_issue' else set())
        need(type(x)==dict and set(x)==fields,'key PIN fields invalid')
        keys=x['keys'] if batch else [{'asset':x['asset'],'revision':x['revision']}]
        need(type(keys)==list and 1<=len(keys)<=20,'select 1 to 20 keys')
        for k in keys:
            need(type(k)==dict and set(k)=={'asset','revision'},'invalid key fields');token(k['asset']);need(type(k['revision'])==int and k['revision']>=0,'invalid key revision')
        need(len({k['asset'] for k in keys})==len(keys),'duplicate key')
        if op=='key_issue':token(x['recipient'])
        if batch:x={**x,'keys':sorted(keys,key=lambda k:k['asset'])};keys=x['keys']
        self.s.u._time(t);fingerprint=digest([s,('pin-batch:' if batch else 'pin:')+op,x]);rid=digest([a,request]);key='frontline:'+rid
        denied=False
        with transaction(self.db):
            need(self.scope(o,a,s)=='guard','guard required');need(self.s.k.verify(),'audit chain invalid')
            old=self.db.execute('SELECT body FROM frontline_receipts WHERE org=? AND actor=? AND request=?',(o,a,request)).fetchone();event=self.db.execute('SELECT body FROM events WHERE org=? AND request=?',(o,key)).fetchone()
            if old:
                b=json.loads(old[0]);need(event is not None and json.loads(event[0])=={'kind':'frontline_receipt','hash':digest(b)},'receipt integrity');need(b['fingerprint']==fingerprint,'request collision');return b
            need(event is None,'receipt missing');self.r._current_clock(o,s,t)
            need(self.s._shift(o,s)['holder']==a,'not on duty')
            assets=[];recipients=set();lost=self.r._state(o,s)[2]
            for k in keys:
                asset=self.s._asset(o,s,k['asset']);need(asset['rev']==k['revision'],'stale key revision')
                recipient=x.get('recipient') if op=='key_issue' else asset['holder']
                need(recipient is not None and (asset['holder'] is None if op=='key_issue' else True),'custody mismatch')
                self.s._permit(o,recipient,s,{'recipient'});self.auth.authorize_principal(o,recipient)
                need(self.auth._owner(o,a)!=self.auth._owner(o,recipient),'independent recipient required')
                if op=='key_issue':
                    need(k['asset'] not in lost,'key exception open');self.s.key_policy.check(o,s,k['asset'],recipient,t)
                need(not self.db.execute("SELECT 1 FROM sec_proposals WHERE org=? AND site=? AND asset=? AND rev=? AND state='pending' AND at>=?",(o,s,k['asset'],asset['rev'],t-30)).fetchone(),'key transfer already pending')
                assets.append(asset);recipients.add(recipient)
            need(len(recipients)==1,'all keys must have the same recipient');recipient=next(iter(recipients))
            if not self.pins.verify_attempt(o,recipient,pin):denied=True
            else:
                results=[]
                for asset in assets:
                    pid=self.s.propose(o,a,s,asset['id'],recipient,'issue' if op=='key_issue' else 'return',t)
                    self.s.confirm(o,recipient,pid,t)
                    results.append({'proposal':pid,'confirmed':True,'recipient':recipient,'asset':asset['id'],'revision':asset['rev']+1,'method':'recipient_pin'})
                val={'keys':results,'confirmed':True,'recipient':recipient,'method':'recipient_pin','count':len(results)} if batch else results[0]
                b={'request':request,'fingerprint':fingerprint,'operation':op,'site':s,'recorded_at':t,'result':val,'status':'recorded'}
                self.db.execute('INSERT INTO frontline_receipts VALUES(?,?,?,?)',(o,a,request,canonical(b)));self.s.k._append(o,key,{'kind':'frontline_receipt','hash':digest(b)})
        if denied:raise Rejected('invalid or unavailable key PIN')
        return b
    def _execute(self,o,a,s,rid,op,x,t):
        r=self.r;sec=self.s
        if op=='arrive':return {'note':r.arrive(o,a,s,rid,x['visit'],x['reference'],x['due'],t)}
        if op=='depart':return {'note':r.depart(o,a,s,rid,x['visit'],t)}
        if op=='key_due':return {'note':r.key_due(o,a,s,rid,x['asset'],x['revision'],x['due'],t)}
        if op=='key_missing':return {'note':r.missing(o,a,s,rid,x['asset'],x['reference'],t)}
        if op=='key_resolve':return {'note':r.resolve_key(o,a,s,rid,x['asset'],x['reference'],t)}
        if op=='shift_due':return {'note':r.shift_due(o,a,s,rid,x['revision'],x['due'],t)}
        if op in ('key_issue','key_return'):
            self.auth.authorize_principal(o,x['recipient']);asset=sec._asset(o,s,x['asset']);need(not self.db.execute("SELECT 1 FROM sec_proposals WHERE org=? AND site=? AND asset=? AND rev=? AND state='pending' AND at>=?",(o,s,x['asset'],asset['rev'],t-30)).fetchone(),'key transfer already pending');return {'proposal':sec.propose(o,a,s,x['asset'],x['recipient'],'issue' if op=='key_issue' else 'return',t),'pending_confirmation':True}
        if op=='key_confirm':
            p=self.db.execute('SELECT * FROM sec_proposals WHERE org=? AND site=? AND id=? AND recipient=?',(o,s,x['proposal'],a)).fetchone();need(p is not None,'proposal unavailable');self.auth.authorize_principal(o,p['actor']);sec.confirm(o,a,x['proposal'],t);return {'proposal':x['proposal'],'confirmed':True}
        if op=='handover_propose':
            self.auth.authorize_principal(o,x['incoming']);snapshot=sec.snapshot(o,a,s);need(not self.db.execute("SELECT 1 FROM sec_handovers WHERE org=? AND site=? AND outgoing=? AND snapshot=? AND state='pending' AND at>=?",(o,s,a,snapshot['digest'],t-30)).fetchone(),'handover already pending');return {'proposal':sec.propose_handover(o,a,x['incoming'],s,t),'pending_confirmation':True}
        if op=='handover_confirm':
            p=self.db.execute('SELECT * FROM sec_handovers WHERE org=? AND site=? AND id=? AND incoming=?',(o,s,x['proposal'],a)).fetchone();need(p is not None,'handover unavailable');self.auth.authorize_principal(o,p['outgoing']);sec.confirm_handover(o,a,x['proposal'],t);return {'proposal':x['proposal'],'confirmed':True}
        raise Rejected('unknown operation')
