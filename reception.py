"""Reception lifecycle on the existing security note ledger. Times are integer UTC minutes.
No physical presence inference, no automatic custody change or emergency dispatch.
"""
from security_transaction import transaction
import json,re
from citizen import Rejected,digest,canonical

def need(ok,msg):
    if not ok: raise Rejected(msg)

def token(x):
    need(isinstance(x,str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,80}',x),'invalid reference')
    return x

class Reception:
    def __init__(self,sec): self.s=sec;self.db=sec.db
    def scope(self,org,actor,site,roles={'guard','coordinator','reviewer'}):
        self.s._permit(org,actor,site,roles);self.s._shift(org,site)
    def _duty(self,org,actor,site):
        self.scope(org,actor,site,{'guard'});need(self.s._shift(org,site)['holder']==actor,'not on duty')
    def _rows(self,org,site):
        out=[]
        # Read the same ledger as handover. Never infer visits from old free-text notes.
        for r in self.db.execute('SELECT id,body FROM sec_notes WHERE org=? AND site=?',(org,site)):
            if not r['id'].startswith('reception:'):continue
            b=json.loads(r['body'])
            event=self.db.execute('SELECT seq,body FROM events WHERE org=? AND request=?',(org,'security:note:'+digest([site,r['id']]))).fetchone()
            need(event is not None and json.loads(event['body'])=={'kind':'security_note','site':site,'id':r['id'],'body':b},'reception note integrity')
            out.append((event['seq'],b))
        # Detect deletion as well as mutation of the materialized notes.
        n=sum(1 for r in self.db.execute("SELECT body FROM events WHERE org=? AND request LIKE 'security:note:%'",(org,)) if (b:=json.loads(r[0])).get('site')==site and b.get('id','').startswith('reception:'))
        need(n==len(out),'reception note missing')
        return [b for _,b in sorted(out)]
    def _state(self,org,site):
        visits={};due={};lost={};shift=None
        rows=self._rows(org,site)
        for b in rows:
            kind=b['category'];x=b['data']
            if kind=='visit_in':visits[x['visit']]={**x,'arrived':b['at'],'departed':None}
            elif kind=='visit_out':visits[x['visit']]['departed']=b['at']
            elif kind=='key_due':due[x['asset']]=x
            elif kind=='key_missing':lost[x['asset']]={**x,'reported':b['at']}
            elif kind=='key_resolved':lost.pop(x['asset'])
            elif kind=='shift_due':shift=x
        return visits,due,lost,shift,rows
    def _write(self,org,actor,site,request,kind,data,now,validate):
        token(request);self.s.u._time(now);rid='reception:'+request
        body={'category':kind,'data':data,'actor':actor,'at':now}
        with transaction(self.db):
            if kind=='shift_due':self.scope(org,actor,site,{'coordinator'})
            elif kind=='key_resolved':self.scope(org,actor,site,{'reviewer'})
            else:self._duty(org,actor,site)
            state=self._state(org,site)
            old=self.db.execute('SELECT body FROM sec_notes WHERE org=? AND site=? AND id=?',(org,site,rid)).fetchone()
            if old:
                need(old[0]==canonical(body),'reception request collision');return rid
            self._current_clock(org,site,now)
            validate(state)
            self.db.execute('INSERT INTO sec_notes VALUES(?,?,?,?)',(org,site,rid,canonical(body)))
            self.s._event(org,'note',digest([site,rid]),{'site':site,'id':rid,'body':body})
            return rid
    def arrive(self,org,actor,site,request,visit,reference,due,now):
        self._duty(org,actor,site);token(visit);token(reference);self.s.u._time(due);need(due>=now,'visit deadline')
        def check(st):
            need(visit not in st[0],'visit already recorded')
            need(not any(v['reference']==reference and v['departed'] is None for v in st[0].values()),'reference already visiting')
        return self._write(org,actor,site,request,'visit_in',{'visit':visit,'reference':reference,'due':due},now,check)
    def depart(self,org,actor,site,request,visit,now):
        self._duty(org,actor,site);token(visit)
        def check(st):need(visit in st[0] and st[0][visit]['departed'] is None and now>=st[0][visit]['arrived'],'visit not open')
        return self._write(org,actor,site,request,'visit_out',{'visit':visit},now,check)
    def key_due(self,org,actor,site,request,asset,revision,due,now):
        self._duty(org,actor,site);token(asset);self.s.u._time(due);need(due>=now and type(revision)==int,'key deadline')
        def check(st):
            a=self.s._asset(org,site,asset);need(a['holder'] is not None and a['rev']==revision,'key not issued or revision stale')
        return self._write(org,actor,site,request,'key_due',{'asset':asset,'revision':revision,'due':due},now,check)
    def missing(self,org,actor,site,request,asset,reference,now):
        self._duty(org,actor,site);token(asset);token(reference)
        def check(st):
            self.s._asset(org,site,asset);need(asset not in st[2],'key exception already open')
            self.db.execute("UPDATE sec_proposals SET state='cancelled' WHERE org=? AND site=? AND asset=? AND state='pending' AND target IS NOT NULL",(org,site,asset))
        return self._write(org,actor,site,request,'key_missing',{'asset':asset,'reference':reference},now,check)
    def resolve_key(self,org,actor,site,request,asset,reference,now):
        self.scope(org,actor,site,{'reviewer'});token(asset);token(reference)
        def check(st):need(asset in st[2] and self.s._asset(org,site,asset)['holder'] is None,'unresolved custody or no exception')
        return self._write(org,actor,site,request,'key_resolved',{'asset':asset,'reference':reference},now,check)
    def shift_due(self,org,actor,site,request,revision,due,now):
        self.scope(org,actor,site,{'coordinator'});self.s.u._time(due);need(due>=now and type(revision)==int,'shift deadline')
        def check(st):need(self.s._shift(org,site)['rev']==revision,'shift revision stale')
        return self._write(org,actor,site,request,'shift_due',{'revision':revision,'due':due},now,check)
    def _current_clock(self,org,site,now):
        for r in self.db.execute("SELECT body FROM events WHERE org=? AND request LIKE 'security:%'",(org,)):
            b=json.loads(r[0]);need(b.get('site')!=site or b.get('at',b.get('body',{}).get('at',0))<=now,'current reception clock')
    def report(self,org,actor,site,now):
        self.scope(org,actor,site);self.s.u._time(now);need(self.s.k.verify(),'audit chain invalid')
        visits,due,lost,shift,rows=self._state(org,site)
        # Current recorded state, not historical reconstruction.
        self._current_clock(org,site,now)
        current=self.s._shift(org,site);keys=[]
        for a in self.db.execute('SELECT * FROM sec_assets WHERE org=? AND site=? ORDER BY id',(org,site)):
            deadline=due.get(a['id']);d=deadline['due'] if deadline and deadline['revision']==a['rev'] and a['holder'] is not None else None
            keys.append({'asset':a['id'],'revision':a['rev'],'holder_recorded':a['holder'] is not None,'due':d,'overdue':d is not None and now>d,'missing_reported':a['id'] in lost})
        active=[{'visit':v['visit'],'arrived':v['arrived'],'due':v['due'],'overdue':now>v['due']} for v in visits.values() if v['departed'] is None]
        sd=shift['due'] if shift and shift['revision']==current['rev'] else None
        return {'site':site,'as_of':now,'open_visits':active,'keys':keys,'shift_revision':current['rev'],'handover_due':sd,'handover_overdue':sd is not None and now>sd,'source_notes':[{'request':r['id'],'hash':digest(json.loads(r['body']))} for r in self.db.execute("SELECT id,body FROM sec_notes WHERE org=? AND site=? AND id LIKE 'reception:%' ORDER BY id",(org,site))], 'scope_note':'Recorded state only; no verified physical presence or automatic actions.'}
