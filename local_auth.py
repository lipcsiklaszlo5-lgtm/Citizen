"""Loopback Work authentication. Account administration is local CLI only.
Sessions are intentionally process-local and never persisted as bearer tokens.
"""
import hashlib,hmac,re,secrets,time
from citizen import Rejected

ROLES={'coordinator','reviewer','director','guard','recipient'}
class AuthDenied(Rejected):pass
class AuthThrottled(AuthDenied):pass

def password_hash(password,salt):
 return hashlib.scrypt(password.encode('utf-8'),salt=salt,n=32768,r=8,p=1,maxmem=64*1024*1024,dklen=32)

class LocalAuth:
 def __init__(self,w,clock=time.monotonic,wall=time.time):
  self.w=w;self.db=w.db;self.clock=clock;self.wall=wall;self.sessions={};self.failures=[]
  self.db.execute('''CREATE TABLE IF NOT EXISTS work_accounts(username TEXT PRIMARY KEY,org TEXT NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,salt BLOB NOT NULL,verifier BLOB NOT NULL,enabled INTEGER NOT NULL,generation INTEGER NOT NULL,UNIQUE(org,actor))''');self.db.execute('CREATE TABLE IF NOT EXISTS work_memberships(username TEXT NOT NULL,org TEXT NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,expires INTEGER,revoked INTEGER,PRIMARY KEY(org,actor),UNIQUE(username,org))');self.db.commit()
 def _role(self,org,actor):
  role=self.w.k._actor(org,actor)
  if role not in ROLES:raise AuthDenied('unsupported Work role')
  return role
 def _account(self,name):return self.db.execute('SELECT * FROM work_accounts WHERE username=?',(name,)).fetchone()
 def _audit(self,org,actor,name,kind):
  self.w.k._append(org,'auth:'+secrets.token_hex(16),{'kind':kind,'actor':actor,'account':name,'at':int(time.time()//60)})
 def provision(self,name,org,actor,password):
  if not isinstance(name,str) or not re.fullmatch(r'[a-zA-Z0-9_.-]{3,64}',name):raise Rejected('invalid account name')
  role=self._role(org,actor);salt,verifier=self._secret(password)
  with self.db:
   self.db.execute('BEGIN IMMEDIATE')
   if self._account(name) or self._owner(org,actor):raise Rejected('account already exists for name or principal')
   self.db.execute('INSERT INTO work_accounts VALUES(?,?,?,?,?,?,1,1)',(name,org,actor,role,salt,verifier));self._audit(org,actor,name,'work_account_created')
 @staticmethod
 def _secret(password):
  if not isinstance(password,str) or not 12<=len(password)<=256:raise Rejected('password must contain 12–256 characters')
  salt=secrets.token_bytes(16);return salt,password_hash(password,salt)
 def reset(self,name,password):
  row=self._account(name)
  if not row:raise Rejected('unknown account')
  salt,verifier=self._secret(password);role=self._role(row['org'],row['actor'])
  with self.db:
   self.db.execute('UPDATE work_accounts SET salt=?,verifier=?,role=?,enabled=1,generation=generation+1 WHERE username=?',(salt,verifier,role,name));self._audit(row['org'],row['actor'],name,'work_account_reset')
 def disable(self,name):
  row=self._account(name)
  if not row:raise Rejected('unknown account')
  with self.db:
   self.db.execute('UPDATE work_accounts SET enabled=0,generation=generation+1 WHERE username=?',(name,));self._audit(row['org'],row['actor'],name,'work_account_disabled')
 def _owner(self,org,actor):
  row=self.db.execute('SELECT username FROM work_accounts WHERE org=? AND actor=?',(org,actor)).fetchone()
  if row:return row[0]
  row=self.db.execute('SELECT username FROM work_memberships WHERE org=? AND actor=?',(org,actor)).fetchone()
  return row[0] if row else None
 def grant(self,name,org,actor,expires=None):
  # Local trusted administrator only. Expiry is absolute UTC Unix seconds.
  if expires is not None and (type(expires) is not int or not self.wall()<expires<=253402300799):raise Rejected('invalid membership expiry')
  with self.db:
   self.db.execute('BEGIN IMMEDIATE');account=self._account(name)
   if not account or not account['enabled']:raise Rejected('account unavailable')
   if org==account['org'] or self._owner(org,actor) or self.db.execute('SELECT 1 FROM work_memberships WHERE username=? AND org=?',(name,org)).fetchone():raise Rejected('membership or principal already reserved')
   role=self._role(org,actor)
   self.db.execute('INSERT INTO work_memberships VALUES(?,?,?,?,?,NULL)',(name,org,actor,role,expires))
   self.w.k._append(org,'auth:'+secrets.token_hex(16),{'kind':'work_membership_granted','account':name,'actor':actor,'role':role,'expires_utc':expires,'at':int(self.wall()//60)})
 def revoke(self,name,org):
  with self.db:
   self.db.execute('BEGIN IMMEDIATE');r=self.db.execute('SELECT * FROM work_memberships WHERE username=? AND org=?',(name,org)).fetchone()
   if not r:raise Rejected('unknown secondary membership')
   if r['revoked'] is not None:return
   at=int(self.wall());self.db.execute('UPDATE work_memberships SET revoked=? WHERE username=? AND org=?',(at,name,org))
   self.w.k._append(org,'auth:'+secrets.token_hex(16),{'kind':'work_membership_revoked','account':name,'actor':r['actor'],'at':at//60})
 def _valid(self,row):
  try:return self._role(row['org'],row['actor'])==row['role']
  except Rejected:return False
 def memberships(self,name):
  account=self._account(name)
  if not account or not account['enabled']:return []
  rows=[account] if self._valid(account) else []
  rows.extend(r for r in self.db.execute('SELECT * FROM work_memberships WHERE username=? ORDER BY org',(name,)) if r['revoked'] is None and (r['expires'] is None or self.wall()<r['expires']) and self._valid(r))
  return [self._identity(r) for r in rows]
 def authorize_principal(self,org,actor):
  name=self._owner(org,actor)
  if not name or not any(r['org']==org and r['actor']==actor for r in self.memberships(name)):raise Rejected('Work account unavailable')
 def city_scope(self,actor,orgs):
  # Legacy engine uses one actor ID across all orgs; never infer identity from that ID.
  owners={self._owner(org,actor) for org in orgs}
  if len(owners)!=1 or None in owners:raise Rejected('explicit cross-organization identity required')
  name=next(iter(owners));active={(r['org'],r['actor'],r['role']) for r in self.memberships(name)}
  if not all((org,actor,'director') in active for org in orgs):raise Rejected('explicit cross-organization identity required')
 def switch(self,token,org):
  identity=self.resolve(token);key=self._key(token)
  matches=[r for r in self.memberships(identity['username']) if r['org']==org]
  if not matches:raise Rejected('membership unavailable')
  name,generation,created,last,_=self.sessions[key];self.sessions[key]=(name,generation,created,last,org)
  return matches[0]
 def _prune(self):
  now=self.clock();self.failures=[x for x in self.failures if now-x<60]
  self.sessions={k:v for k,v in self.sessions.items() if now-v[2]<28800 and now-v[3]<1800}
  return now
 def login(self,name,password):
  now=self._prune()
  if len(self.failures)>=5:raise AuthThrottled('too many login attempts; try again later')
  row=self._account(name) if isinstance(name,str) and len(name)<=64 else None
  valid=isinstance(password,str) and len(password)<=256
  # Unknown accounts perform the same KDF, avoiding an inexpensive enumeration path.
  actual=password_hash(password if valid else '',row['salt'] if row else b'\0'*16)
  matched=hmac.compare_digest(actual,row['verifier'] if row else b'\0'*32)
  if not (valid and matched and row and row['enabled']):
   self.failures.append(now);raise AuthDenied('invalid credentials')
  active=self.memberships(name)
  if not active:
   self.failures.append(now);raise AuthDenied('invalid credentials')
  if len(self.sessions)>=128:raise AuthThrottled('session capacity reached')
  identity=active[0];token=secrets.token_urlsafe(32);self.sessions[self._key(token)]=(name,row['generation'],now,now,identity['org'])
  return token,identity
 @staticmethod
 def _key(token):return hashlib.sha256(token.encode()).digest()
 @staticmethod
 def _identity(row):return {k:row[k] for k in ('username','org','actor','role')}
 def resolve(self,token,*,touch=True):
  now=self._prune();key=self._key(token) if isinstance(token,str) and len(token)<=128 else None;session=self.sessions.get(key)
  if session:
   name,generation,created,last,org=session;row=self._account(name)
   if row and row['enabled'] and row['generation']==generation:
    for identity in self.memberships(name):
     if identity['org']==org:
      self.sessions[key]=(name,generation,created,now if touch else last,org);return identity
   self.sessions.pop(key,None)
  raise AuthDenied('login required')
 def logout(self,token):
  if isinstance(token,str) and len(token)<=128:self.sessions.pop(self._key(token),None)
