"""Synthetic, role-scoped custody and handover + municipal task bridge. No live authority."""
from security_transaction import transaction
import json
from citizen import Rejected, digest, canonical

class SecurityOps:
    def __init__(self,u,access):
        self.u=u; self.k=u.k; self.db=u.db
        self.access={k:frozenset(v) for k,v in access.items()}
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS sec_assets(org TEXT,site TEXT,id TEXT,holder TEXT,rev INTEGER NOT NULL, PRIMARY KEY(org,site,id));
        CREATE TABLE IF NOT EXISTS sec_proposals(id TEXT PRIMARY KEY,org TEXT,site TEXT,asset TEXT,actor TEXT,recipient TEXT,target TEXT,rev INTEGER,at INTEGER,state TEXT);
        CREATE TABLE IF NOT EXISTS sec_shifts(org TEXT,site TEXT,holder TEXT,rev INTEGER,PRIMARY KEY(org,site));
        CREATE TABLE IF NOT EXISTS sec_handovers(id TEXT PRIMARY KEY,org TEXT,site TEXT,outgoing TEXT,incoming TEXT,snapshot TEXT,at INTEGER,state TEXT);
        CREATE TABLE IF NOT EXISTS sec_notes(org TEXT,site TEXT,id TEXT,body TEXT,PRIMARY KEY(org,site,id));
        CREATE TABLE IF NOT EXISTS sec_policy(id INTEGER PRIMARY KEY CHECK(id=1), hash TEXT);
        ''')
        h=digest(sorted((o,a,sorted(s)) for (o,a),s in self.access.items()))
        with self.db:
            r=self.db.execute('SELECT hash FROM sec_policy').fetchone()
            if r and r[0]!=h:raise Rejected('security policy migration required')
            if not r:
                self.db.execute('INSERT INTO sec_policy VALUES(1,?)',(h,))
                self.k._append(u.center,'security:policy:'+h,{'kind':'security_policy','hash':h})
        from reception import Reception
        self.reception=Reception(self);u.security_ops=self
        from key_policy import KeyPolicy
        self.key_policy=KeyPolicy(self)
    def _permit(self,org,actor,site,roles):
        if self.k._actor(org,actor) not in roles or site not in self.access.get((org,actor),()):raise Rejected('site or role denied')
    def _event(self,org,kind,id,body):
        self.k._append(org,'security:'+kind+':'+id,{'kind':'security_'+kind,**body})
    def seed(self,org,site,asset,guard):
        self._permit(org,guard,site,{'guard'})
        with transaction(self.db):
            self.db.execute('INSERT INTO sec_assets VALUES(?,?,?,NULL,0)',(org,site,asset))
            self.db.execute('INSERT OR IGNORE INTO sec_shifts VALUES(?,?,?,0)',(org,site,guard))
            self._event(org,'seed',digest([site,asset]),{'site':site,'asset':asset})
    def _asset(self,org,site,asset):
        a=self.db.execute('SELECT * FROM sec_assets WHERE org=? AND site=? AND id=?',(org,site,asset)).fetchone()
        if not a:raise Rejected('unknown asset')
        return a
    def _shift(self,org,site):
        r=self.db.execute('SELECT * FROM sec_shifts WHERE org=? AND site=?',(org,site)).fetchone()
        if not r:raise Rejected('unknown shift')
        return r
    def propose(self,org,actor,site,asset,recipient,action,now):
        self.u._time(now);self._permit(org,actor,site,{'guard'});self._permit(org,recipient,site,{'recipient'})
        if actor==recipient or action not in ('issue','return'):raise Rejected('invalid transfer')
        with transaction(self.db):
            a=self._asset(org,site,asset)
            if self._shift(org,site)['holder']!=actor:raise Rejected('not on duty')
            if action=='issue':self.key_policy.check(org,site,asset,recipient,now)
            if action=='issue' and asset in self.reception._state(org,site)[2]:raise Rejected('key exception open')
            if (action=='issue' and a['holder'] is not None) or (action=='return' and a['holder']!=recipient):raise Rejected('custody mismatch')
            target=recipient if action=='issue' else None
            pid=digest([org,site,asset,actor,recipient,target,a['rev'],now]);old=self.db.execute('SELECT id FROM sec_proposals WHERE id=?',(pid,)).fetchone()
            if old:return pid
            self.db.execute('INSERT INTO sec_proposals VALUES(?,?,?,?,?,?,?,?,?,?)',(pid,org,site,asset,actor,recipient,target,a['rev'],now,'pending'))
            self._event(org,'proposal',pid,{'site':site,'asset':asset,'actor':actor,'recipient':recipient,'action':action,'rev':a['rev'],'at':now});return pid
    def confirm(self,org,actor,pid,now):
        self.u._time(now)
        with transaction(self.db):
            p=self.db.execute('SELECT * FROM sec_proposals WHERE id=? AND org=?',(pid,org)).fetchone()
            if not p:raise Rejected('unknown proposal')
            self._permit(org,actor,p['site'],{'recipient'})
            if p['recipient']!=actor or p['state']!='pending' or not p['at']<=now<=p['at']+30:raise Rejected('invalid confirmation')
            self._permit(org,p['actor'],p['site'],{'guard'})
            a=self._asset(org,p['site'],p['asset'])
            if p['target'] is not None:self.key_policy.check(org,p['site'],p['asset'],actor,now)
            if p['target'] is not None and p['asset'] in self.reception._state(org,p['site'])[2]:raise Rejected('key exception open')
            if a['rev']!=p['rev'] or self._shift(org,p['site'])['holder']!=p['actor']:raise Rejected('stale proposal')
            self.db.execute('UPDATE sec_assets SET holder=?,rev=rev+1 WHERE org=? AND site=? AND id=?',(p['target'],org,p['site'],p['asset']))
            self.db.execute("UPDATE sec_proposals SET state='confirmed' WHERE id=?",(pid,))
            self._event(org,'confirm',pid,{'site':p['site'],'asset':p['asset'],'actor':actor,'at':now,'revision':a['rev']+1})
    def note(self,org,actor,site,id,category,ref,now):
        self.u._time(now);self._permit(org,actor,site,{'guard','coordinator'})
        if not isinstance(id,str) or id.startswith('reception:'):raise Rejected('reserved note id')
        if category not in ('maintenance','handover_note','contractor_arrival','contractor_departure','public_hazard','waste') or not isinstance(ref,str) or not ref.strip():raise Rejected('invalid note')
        body={'category':category,'evidence_ref':ref,'actor':actor,'at':now}
        with transaction(self.db):
            if self.k._actor(org,actor)=='guard' and self._shift(org,site)['holder']!=actor:raise Rejected('not on duty')
            old=self.db.execute('SELECT body FROM sec_notes WHERE org=? AND site=? AND id=?',(org,site,id)).fetchone()
            if old:
                if old[0]!=canonical(body):raise Rejected('note collision')
                return
            self.db.execute('INSERT INTO sec_notes VALUES(?,?,?,?)',(org,site,id,canonical(body)))
            self._event(org,'note',digest([site,id]),{'site':site,'id':id,'body':body})
    def snapshot(self,org,actor,site):
        self._permit(org,actor,site,{'guard','reviewer'});s=self._shift(org,site)
        assets=[list(r) for r in self.db.execute('SELECT id,holder,rev FROM sec_assets WHERE org=? AND site=? ORDER BY id',(org,site))]
        notes=[list(r) for r in self.db.execute('SELECT id,body FROM sec_notes WHERE org=? AND site=? ORDER BY id',(org,site))]
        return {'holder':s['holder'],'rev':s['rev'],'assets':assets,'note_count':len(notes),'digest':digest([org,site,s['holder'],s['rev'],assets,notes])}
    def propose_handover(self,org,outgoing,incoming,site,now):
        self.u._time(now)
        for a in (outgoing,incoming):self._permit(org,a,site,{'guard'})
        if outgoing==incoming:raise Rejected('independent handover')
        with transaction(self.db):
            s=self.snapshot(org,outgoing,site)
            if s['holder']!=outgoing:raise Rejected('not on duty')
            pid=digest([org,site,outgoing,incoming,s['digest'],now])
            if self.db.execute('SELECT 1 FROM sec_handovers WHERE id=?',(pid,)).fetchone():return pid
            self.db.execute('INSERT INTO sec_handovers VALUES(?,?,?,?,?,?,?,?)',(pid,org,site,outgoing,incoming,s['digest'],now,'pending'))
            self._event(org,'handover_proposed',pid,{'site':site,'outgoing':outgoing,'incoming':incoming,'snapshot':s['digest'],'at':now});return pid
    def confirm_handover(self,org,incoming,pid,now):
        self.u._time(now)
        with transaction(self.db):
            p=self.db.execute('SELECT * FROM sec_handovers WHERE org=? AND id=?',(org,pid)).fetchone()
            if not p:raise Rejected('unknown handover')
            site=p['site'];self._permit(org,incoming,site,{'guard'});self._permit(org,p['outgoing'],site,{'guard'})
            if p['incoming']!=incoming or p['state']!='pending' or not p['at']<=now<=p['at']+30:raise Rejected('invalid handover confirmation')
            s=self.snapshot(org,p['outgoing'],site)
            if s['holder']!=p['outgoing'] or s['digest']!=p['snapshot']:raise Rejected('stale handover')
            self.db.execute('UPDATE sec_shifts SET holder=?,rev=rev+1 WHERE org=? AND site=?',(incoming,org,site))
            self.db.execute("UPDATE sec_proposals SET state='cancelled' WHERE org=? AND site=? AND state='pending'",(org,site))
            self.db.execute("UPDATE sec_handovers SET state='cancelled' WHERE org=? AND site=? AND state='pending'",(org,site))
            self.db.execute("UPDATE sec_handovers SET state='confirmed' WHERE id=?",(pid,))
            self._event(org,'handover',pid,{'site':site,'outgoing':p['outgoing'],'incoming':incoming,'snapshot':p['snapshot'],'at':now})
    def route(self,org,actor,site,id,now):
        self.u._time(now);self._permit(org,actor,site,{'coordinator'})
        with transaction(self.db):
            r=self.db.execute('SELECT body FROM sec_notes WHERE org=? AND site=? AND id=?',(org,site,id)).fetchone()
            if not r:raise Rejected('no source')
            b=json.loads(r[0]); mapping={'maintenance':['security_maintenance'],'public_hazard':['municipal_review'],'waste':['municipal_review','municipal_cleanup']}
            if b['category'] not in mapping or now<b['at']:raise Rejected('not routable')
            # Forward no personal or source-evidence content. Separate approved task policy.
            return self.u._submit(org,actor,'security:'+digest([site,id]),mapping[b['category']],site,now,'security_review')
