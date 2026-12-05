"""Opt-in per-site key grants, stored in the existing append-only audit ledger.
Trusted local administration only. Times are UTC Unix minutes; expiration is exclusive.
"""
import json,secrets
from reception import token,need
from security_transaction import transaction

class KeyPolicy:
    def __init__(self,sec):self.s=sec;self.db=sec.db
    def state(self,o,s):
        enabled=False;grants={}
        for row in self.db.execute("SELECT body FROM events WHERE org=? AND request LIKE 'key-policy:%' ORDER BY seq",(o,)):
            b=json.loads(row[0])
            if b['site']!=s:continue
            if b['kind']=='key_policy_enabled':enabled=True
            elif b['kind']=='key_policy_granted':grants[(b['asset'],b['recipient'])]=b
            elif b['kind']=='key_policy_revoked':grants.pop((b['asset'],b['recipient']),None)
        return enabled,grants
    def allowed(self,o,s,asset,recipient,now,state=None):
        enabled,grants=self.state(o,s) if state is None else state
        for row in self.db.execute("SELECT body FROM events WHERE org=? AND request LIKE 'key-policy:%'",(o,)):
            b=json.loads(row[0]);need(b['site']!=s or b['at']<=now,'key policy clock')
        if not enabled:return True
        g=grants.get((asset,recipient))
        return g is not None and g['at']<=now and (g['expires'] is None or now<g['expires'])
    def check(self,o,s,asset,recipient,now):
        need(self.s.k.verify(),'audit chain invalid')
        need(self.allowed(o,s,asset,recipient,now),'individual key permission denied or expired')
    def _append(self,o,s,kind,now,**kw):
        self.s.k._append(o,'key-policy:'+secrets.token_hex(16),{'kind':kind,'site':s,'at':now,**kw})
    def _validate(self,o,s,now):
        token(s);self.s.u._time(now);self.s._shift(o,s);need(self.s.k.verify(),'audit chain invalid');self.s.reception._current_clock(o,s,now)
        for row in self.db.execute("SELECT body FROM events WHERE org=? AND request LIKE 'key-policy:%'",(o,)):
            b=json.loads(row[0]);need(b['site']!=s or b['at']<=now,'key policy clock')
    def enable(self,o,s,now):
        with transaction(self.db):
            self._validate(o,s,now)
            if not self.state(o,s)[0]:self._append(o,s,'key_policy_enabled',now)
    def grant(self,o,s,asset,recipient,now,expires=None):
        token(asset);token(recipient)
        if expires is not None:self.s.u._time(expires);need(expires>now,'invalid key grant expiry')
        with transaction(self.db):
            self._validate(o,s,now);need(self.state(o,s)[0],'enable individual key policy first')
            self.s._asset(o,s,asset);self.s._permit(o,recipient,s,{'recipient'})
            self._append(o,s,'key_policy_granted',now,asset=asset,recipient=recipient,expires=expires)
    def revoke(self,o,s,asset,recipient,now):
        token(asset);token(recipient)
        with transaction(self.db):
            self._validate(o,s,now);enabled,grants=self.state(o,s);need(enabled and (asset,recipient) in grants,'key grant unavailable')
            self._append(o,s,'key_policy_revoked',now,asset=asset,recipient=recipient)
