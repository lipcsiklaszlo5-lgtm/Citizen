"""Synthetic contract reconciliation. No payroll, legal certification or payment authority."""
from citizen import Rejected, digest, canonical
import json

def require(ok,msg):
    if not ok: raise Rejected(msg)

def integer(x): return type(x) is int

def text(x): return isinstance(x,str) and bool(x.strip())

def charge(minutes,rate): return (minutes*rate+30)//60 # explicit half-up HUF

class ContractOps:
    def __init__(self,u):
        self.u=u; self.k=u.k; self.db=u.db
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS svc_contract(id TEXT PRIMARY KEY, body TEXT NOT NULL, hash TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS svc_claim(id TEXT PRIMARY KEY, contract TEXT REFERENCES svc_contract(id), body TEXT NOT NULL, confirmed_by TEXT, confirmed_at INTEGER);
        CREATE TABLE IF NOT EXISTS svc_invoice(contract TEXT PRIMARY KEY REFERENCES svc_contract(id), body TEXT NOT NULL, result TEXT NOT NULL, incident TEXT);
        ''')
    def provision(self,c):
        # Trusted provisioning API, intentionally sandbox only.
        require(set(c)=={'id','provider','client','rate','windows','mode'} and c['mode']=='sandbox' and all(text(c[x]) for x in ('id','provider','client')) and c['provider']!=c['client'] and integer(c['rate']) and c['rate']>0,'contract fields')
        self.k.model(c['provider']); self.k.model(c['client'])
        require(isinstance(c['windows'],list) and bool(c['windows']),'windows')
        by={}
        for w in c['windows']:
            require(set(w)=={'site','start','end'} and text(w['site']) and integer(w['start']) and integer(w['end']) and 0<=w['start']<w['end'],'window')
            by.setdefault(w['site'],[]).append((w['start'],w['end']))
        for ws in by.values():
            ws.sort(); require(all(a[1]<=b[0] for a,b in zip(ws,ws[1:])),'overlapping contract windows')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            require(not self.db.execute('SELECT 1 FROM svc_contract WHERE id=?',(c['id'],)).fetchone(),'contract exists')
            self.db.execute('INSERT INTO svc_contract VALUES(?,?,?)',(c['id'],canonical(c),digest(c)))
            self.k._append(c['client'],'contract:provision:'+c['id'],{'kind':'contract_sandbox','hash':digest(c)})
    def _contract(self,id):
        r=self.db.execute('SELECT body,hash FROM svc_contract WHERE id=?',(id,)).fetchone();require(r is not None,'unknown contract');c=json.loads(r[0]);require(digest(c)==r[1],'contract integrity');return c
    def _open(self,id): require(not self.db.execute('SELECT 1 FROM svc_invoice WHERE contract=?',(id,)).fetchone(),'invoice snapshot frozen')
    def claim(self,org,actor,id,record,now):
        self.u._time(now)
        require(set(record)=={'id','site','worker','start','end','evidence'} and all(text(record[x]) for x in ('id','site','worker','evidence')) and integer(record['start']) and integer(record['end']) and 0<=record['start']<record['end']<=now,'claim fields')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');c=self._contract(id);self._open(id);require(org==c['provider'],'provider scope');self.u._role(org,actor,{'coordinator'});self.u._role(org,record['worker'],{'guard'})
            require(any(w['site']==record['site'] and w['start']<=record['start']<record['end']<=w['end'] for w in c['windows']),'outside contract window')
            old=self.db.execute('SELECT contract,body FROM svc_claim WHERE id=?',(record['id'],)).fetchone()
            b={**record,'submitted_by':actor,'submitted_at':now}
            if old:
                require(old[0]==id and old[1]==canonical(b),'claim collision');return
            # A later claim cannot silently invalidate a frozen cross-contract reconciliation.
            for raw,other in self.db.execute('SELECT s.body,c.body FROM svc_claim s JOIN svc_contract c ON c.id=s.contract JOIN svc_invoice i ON i.contract=c.id'):
                prior=json.loads(raw); pc=json.loads(other)
                require(not (pc['provider']==org and prior['worker']==record['worker'] and prior['start']<record['end'] and record['start']<prior['end']),'conflict with frozen reconciliation; manual exception required')
            self.db.execute('INSERT INTO svc_claim VALUES(?,?,?,NULL,NULL)',(record['id'],id,canonical(b)))
            self.k._append(org,'contract:claim:'+record['id'],{'kind':'service_claim','contract':id,'hash':digest(b)})
    def confirm(self,org,actor,id,claim,now):
        self.u._time(now)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');c=self._contract(id);self._open(id);require(org==c['client'],'client scope');self.u._role(org,actor,{'reviewer'})
            r=self.db.execute('SELECT * FROM svc_claim WHERE contract=? AND id=?',(id,claim)).fetchone();require(r is not None and r['confirmed_by'] is None,'unknown or confirmed claim');b=json.loads(r['body']);require(now>=b['submitted_at'] and actor not in (b['submitted_by'],b['worker']),'independent confirmation')
            self.db.execute('UPDATE svc_claim SET confirmed_by=?,confirmed_at=? WHERE id=?',(actor,now,claim));self.k._append(org,'contract:confirm:'+claim,{'kind':'service_attestation','contract':id,'claim':claim,'actor':actor,'hash':digest(b),'at':now})
    def _calculate(self,c,invoice,now):
        rows=self.db.execute('SELECT * FROM svc_claim WHERE contract=?',(c['id'],)).fetchall(); claims=[(json.loads(r['body']),r['confirmed_by'],r['confirmed_at']) for r in rows]
        require(all(b['submitted_at']<=now and (at is None or at<=now) for b,_,at in claims),'future claim or confirmation')
        expected=sum(w['end']-w['start'] for w in c['windows']); claimed=sum(b['end']-b['start'] for b,_,_ in claims)
        confirmed=[b for b,a,_ in claims if a]; coverage=0; double_site=0
        for w in c['windows']:
            spans=sorted((b['start'],b['end']) for b in confirmed if b['site']==w['site'] and w['start']<=b['start']<b['end']<=w['end']); end=w['start']
            for a,z in spans:
                double_site+=max(0,min(z,end)-a);coverage+=max(0,z-max(a,end));end=max(end,z)
        # All submitted claims, not just confirmed; provider-scoped worker conflicts across contracts.
        allrows=self.db.execute('SELECT s.body,c.body FROM svc_claim s JOIN svc_contract c ON c.id=s.contract').fetchall(); by={}
        for raw,contract in allrows:
            other=json.loads(contract);b=json.loads(raw)
            if other['provider']==c['provider'] and b['submitted_at']<=now:by.setdefault(b['worker'],[]).append((b['start'],b['end'],other['id'],b['id']))
        conflicts=set()
        for spans in by.values():
            spans.sort();active=[]
            for a,z,cid,bid in spans:
                active=[x for x in active if x[0]>a]
                for _,prev_c,prev_id in active:
                    if c['id'] in (cid,prev_c):conflicts.add(tuple(sorted((bid,prev_id))))
                active.append((z,cid,bid))
        missing=expected-coverage; unconfirmed=sum(a is None for _,a,_ in claims); candidate=charge(coverage,c['rate']);issues=[]
        if missing:issues.append('coverage_gap')
        if double_site:issues.append('duplicate_coverage')
        if conflicts:issues.append('worker_overlap')
        if unconfirmed:issues.append('unconfirmed_claim')
        if invoice['minutes']!=claimed:issues.append('invoice_minutes_mismatch')
        if invoice['amount']!=candidate:issues.append('invoice_amount_mismatch')
        return {'status':'review_required' if issues else 'consistent_not_approved','issues':issues,'required_minutes':expected,'claimed_minutes':claimed,'confirmed_coverage_minutes':coverage,'missing_minutes':missing,'duplicate_confirmed_minutes':double_site,'worker_overlap_pairs':len(conflicts),'unconfirmed_claims':unconfirmed,'candidate_amount_huf':candidate,'invoice_amount_huf':invoice['amount'],'difference_huf':invoice['amount']-candidate,'snapshot_hash':digest([c,sorted([(b,a,t) for b,a,t in claims],key=lambda x:x[0]['id']),invoice]),'payment_authorized':False}
    def reconcile(self,org,actor,id,invoice,now):
        self.u._time(now);require(set(invoice)=={'ref','minutes','amount'} and text(invoice['ref']) and all(integer(invoice[x]) and invoice[x]>=0 for x in ('minutes','amount')),'invoice fields')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');c=self._contract(id);require(org==c['client'],'client scope');self.u._role(org,actor,{'coordinator'});require(now>=max(w['end'] for w in c['windows']),'period incomplete')
            old=self.db.execute('SELECT body,result FROM svc_invoice WHERE contract=?',(id,)).fetchone()
            if old:require(old[0]==canonical(invoice),'invoice snapshot frozen');return json.loads(old[1])
            for raw,other in self.db.execute('SELECT i.body,c.body FROM svc_invoice i JOIN svc_contract c ON c.id=i.contract'):
                prior=json.loads(raw); pc=json.loads(other)
                require(not (pc['client']==org and pc['provider']==c['provider'] and prior['ref']==invoice['ref']),'duplicate invoice reference')
            result=self._calculate(c,invoice,now)
            incident=None
            if result['issues']:incident=self.u._submit(org,actor,'contract:'+id,['contract_review'],'restricted',now,'contract_reconciliation')
            result['incident']=incident
            self.db.execute('INSERT INTO svc_invoice VALUES(?,?,?,?)',(id,canonical(invoice),canonical(result),incident));self.k._append(org,'contract:invoice:'+id,{'kind':'contract_reconciliation','actor':actor,'at':now,'snapshot':result['snapshot_hash'],'issues':result['issues'],'incident':incident});return result
