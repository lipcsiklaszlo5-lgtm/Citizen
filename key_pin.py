"""Local key-only PIN credentials. Never issue a session or store a plaintext PIN."""
import re,secrets,hmac
from citizen import Rejected,digest
from local_auth import password_hash
from security_transaction import transaction

class KeyPIN:
    def __init__(self,auth):
        self.auth=auth;self.db=auth.db
        self.db.execute('CREATE TABLE IF NOT EXISTS key_pin_credentials(org TEXT,actor TEXT,salt BLOB NOT NULL,verifier BLOB NOT NULL,generation INTEGER NOT NULL,PRIMARY KEY(org,actor))')
        self.db.execute('CREATE TABLE IF NOT EXISTS key_pin_failures(org TEXT,at REAL NOT NULL)')
        self.db.execute('CREATE INDEX IF NOT EXISTS key_pin_failure_org ON key_pin_failures(org,at)')
        self.db.commit()
    def _row(self,o,a):
        return self.db.execute('SELECT * FROM key_pin_credentials WHERE org=? AND actor=?',(o,a)).fetchone()
    def eligible(self,o,a):
        self.auth.authorize_principal(o,a)
        if self.auth._role(o,a)!='recipient':raise Rejected('key recipient required')
        account=self.auth._account(self.auth._owner(o,a))
        return account['generation']
    def set(self,o,a,pin):
        if not isinstance(pin,str) or not re.fullmatch('[0-9]{4}',pin):raise Rejected('PIN must be four digits')
        if pin in ('0000','1111','2222','3333','4444','5555','6666','7777','8888','9999','1234','4321','0123','9876'):raise Rejected('choose a less predictable PIN')
        salt=secrets.token_bytes(16);v=password_hash(pin,salt)
        with transaction(self.db):
            g=self.eligible(o,a)
            self.db.execute('INSERT INTO key_pin_credentials VALUES(?,?,?,?,?) ON CONFLICT(org,actor) DO UPDATE SET salt=excluded.salt,verifier=excluded.verifier,generation=excluded.generation',(o,a,salt,v,g))
            self.auth._audit(o,a,self.auth._owner(o,a),'key_pin_set')
    def revoke(self,o,a):
        with transaction(self.db):
            if not self._row(o,a):raise Rejected('PIN not configured')
            self.db.execute('DELETE FROM key_pin_credentials WHERE org=? AND actor=?',(o,a))
            self.auth._audit(o,a,self.auth._owner(o,a),'key_pin_revoked')
    def available(self,o,a):
        try:g=self.eligible(o,a)
        except Rejected:return False
        row=self._row(o,a);return row is not None and row['generation']==g
    def verify_attempt(self,o,a,pin):
        # Called inside the same write transaction as custody mutation. A false
        # result must commit the failure counter before the caller rejects.
        now=self.auth.wall()
        self.db.execute('DELETE FROM key_pin_failures WHERE at<=?',(now-300,))
        if self.db.execute('SELECT count(*) FROM key_pin_failures WHERE org=?',(o,)).fetchone()[0]>=5:raise Rejected('PIN temporarily unavailable; try later')
        row=self._row(o,a);valid=isinstance(pin,str) and re.fullmatch('[0-9]{4}',pin) is not None
        actual=password_hash(pin if valid else '',row['salt'] if row else b'\0'*16)
        match=hmac.compare_digest(actual,row['verifier'] if row else b'\0'*32)
        if valid and match and self.available(o,a):return True
        self.db.execute('INSERT INTO key_pin_failures VALUES(?,?)',(o,now));return False
