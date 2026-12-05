"""Citizen experimental kernel. Python stdlib only. No production security claims."""
import sqlite3, json, hashlib, time, collections

def canonical(x): return json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
def digest(x): return hashlib.sha256(canonical(x).encode()).hexdigest()
class Rejected(Exception): pass

def discover(traces):
    """Infer observed state transitions; never infer permissions from observations."""
    found = collections.defaultdict(set)
    for t in traces:
        found[t['action']].add((t['before'], t['after']))
    return {k: sorted(v) for k,v in sorted(found.items())}

def compile_model(spec):
    """Validate declarative configuration. No dynamically generated executable code."""
    for k in ('name','version','types','actions','rules'):
        if k not in spec: raise Rejected('missing '+k)
    if not isinstance(spec['version'],int) or spec['version']<1: raise Rejected('version')
    types,actions=spec['types'],spec['actions']
    if not types or not actions: raise Rejected('empty model')
    for k,states in types.items():
        if not states or len(set(states))!=len(states): raise Rejected('states '+k)
    for name,a in actions.items():
        if a['type'] not in types or not a['roles']: raise Rejected('type or role '+name)
        if not a['from'] or not set(a['from']+[a['to']])<=set(types[a['type']]): raise Rejected('invalid transition '+name)
        if set(a.get('required',[])) - {'recipient','note','evidence','assignee'}: raise Rejected('unknown field')
        if a.get('custody') not in (None,'take','return'): raise Rejected('custody operation')
        if a.get('custody') and 'recipient' not in a.get('required',[]): raise Rejected('custody recipient required')
    for r in spec['rules']:
        if r['type'] not in types or r['state'] not in types[r['type']] or r['after_seconds']<0 or r['action'] not in actions: raise Rejected('rule')
        a=actions[r['action']]
        if a['type']!=r['type'] or r['state'] not in a['from'] or 'system' not in a['roles'] or a.get('required') or a.get('custody') or a['to']==r['state']: raise Rejected('unsafe automation')
    return json.loads(canonical(spec))

class Kernel:
    def __init__(self, path=':memory:'):
        self.db=sqlite3.connect(path); self.db.row_factory=sqlite3.Row
        self.db.executescript('''PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS models(org TEXT, version INTEGER, spec TEXT, hash TEXT, PRIMARY KEY(org,version));
        CREATE TABLE IF NOT EXISTS objects(org TEXT,id TEXT,type TEXT,state TEXT,holder TEXT,changed INTEGER,PRIMARY KEY(org,id));
        CREATE TABLE IF NOT EXISTS actors(org TEXT,id TEXT,role TEXT,PRIMARY KEY(org,id));
        CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY,org TEXT,request TEXT,body TEXT,prev TEXT,hash TEXT,UNIQUE(org,request));''')
    def model(self,org):
        row=self.db.execute('SELECT spec,hash FROM models WHERE org=? ORDER BY version DESC LIMIT 1',(org,)).fetchone()
        if not row: raise Rejected('unknown organization')
        s=json.loads(row['spec'])
        if digest(s)!=row['hash']: raise Rejected('model hash mismatch')
        return s
    def _append(self,org,req,body):
        last=self.db.execute('SELECT seq,hash FROM events ORDER BY seq DESC LIMIT 1').fetchone()
        seq,prev=(last['seq']+1,last['hash']) if last else (1,'0'*64)
        h=digest({'seq':seq,'org':org,'request':req,'body':body,'prev':prev})
        self.db.execute('INSERT INTO events VALUES(?,?,?,?,?,?)',(seq,org,req,canonical(body),prev,h))
        return h
    def install(self,org,spec):
        spec=compile_model(spec)
        with self.db:
            old=self.db.execute('SELECT MAX(version) FROM models WHERE org=?',(org,)).fetchone()[0]
            if old is not None and spec['version']!=old+1: raise Rejected('nonsequential upgrade')
            if old is None and spec['version']!=1: raise Rejected('initial version')
            for o in self.db.execute('SELECT type,state FROM objects WHERE org=?',(org,)):
                if o['state'] not in spec['types'].get(o['type'],[]): raise Rejected('migration required')
            self.db.execute('INSERT INTO models VALUES(?,?,?,?)',(org,spec['version'],canonical(spec),digest(spec)))
            self._append(org,'model:'+str(spec['version']),{'kind':'model','version':spec['version'],'spec_hash':digest(spec)})
    def actor(self,org,id,role):
        self.model(org)
        with self.db:
            self.db.execute('INSERT INTO actors VALUES(?,?,?)',(org,id,role))
            self._append(org,'actor:'+id,{'kind':'actor','actor':id,'role':role})
    def seed(self,org,id,typ,state,now):
        s=self.model(org)
        if state not in s['types'].get(typ,[]): raise Rejected('seed state')
        with self.db:
            self.db.execute('INSERT INTO objects VALUES(?,?,?,?,?,?)',(org,id,typ,state,None,now))
            self._append(org,'seed:'+id,{'kind':'seed','id':id,'type':typ,'state':state,'at':now})
    def _actor(self,org,actor):
        row=self.db.execute('SELECT role FROM actors WHERE org=? AND id=?',(org,actor)).fetchone()
        if not row: raise Rejected('unknown actor')
        return row['role']
    def _object(self,org,id):
        row=self.db.execute('SELECT * FROM objects WHERE org=? AND id=?',(org,id)).fetchone()
        if not row: raise Rejected('unknown object')
        return dict(row)
    def apply(self,org,actor,req,operations,now,*,_internal=False):
        if not operations or not req or req.startswith(('model:','actor:','seed:')): raise Rejected('invalid request')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            role=self._actor(org,actor)
            if (role=='system') != _internal: raise Rejected('system only')
            fingerprint=digest({'actor':actor,'operations':operations})
            old=self.db.execute('SELECT body,hash FROM events WHERE org=? AND request=?',(org,req)).fetchone()
            if old:
                if json.loads(old['body']).get('fingerprint')!=fingerprint: raise Rejected('request collision')
                return old['hash']
            s=self.model(org); changes=[]
            for op in operations:
                a=s['actions'].get(op['action'])
                if not a or role not in a['roles']: raise Rejected('forbidden action')
                o=self._object(org,op['id']); p=op.get('params',{})
                if a['type']!=o['type'] or o['state'] not in a['from']: raise Rejected('invalid state or type')
                if now<o['changed']: raise Rejected('time reversal')
                if any(not isinstance(p.get(k),str) or not p[k].strip() for k in a.get('required',[])): raise Rejected('missing evidence or fields')
                if 'assignee' in a.get('required',[]): self._actor(org,p['assignee'])
                holder=o['holder']
                if a.get('custody')=='take':
                    if holder is not None: raise Rejected('already held')
                    self._actor(org,p['recipient']); holder=p['recipient']
                if a.get('custody')=='return':
                    if holder is None or p['recipient']!=holder: raise Rejected('wrong holder')
                    holder=None
                self.db.execute('UPDATE objects SET state=?,holder=?,changed=? WHERE org=? AND id=?',(a['to'],holder,now,org,op['id']))
                changes.append({'id':op['id'],'type':o['type'],'action':op['action'],'before':o['state'],'after':a['to'],'holder_before':o['holder'],'holder_after':holder,'elapsed':now-o['changed'],'params':p})
            return self._append(org,req,{'kind':'operations','actor':actor,'fingerprint':fingerprint,'model_version':s['version'],'at':now,'changes':changes})
    def tick(self,org,now):
        s=self.model(org); count=0
        for i,r in enumerate(s['rules']):
            rows=self.db.execute('SELECT id,changed FROM objects WHERE org=? AND type=? AND state=? AND changed<=?',(org,r['type'],r['state'],now-r['after_seconds'])).fetchall()
            for o in rows:
                req=f"auto:{s['version']}:{i}:{o['id']}:{o['changed']}"
                self.apply(org,'system',req,[{'action':r['action'],'id':o['id']}],now,_internal=True); count+=1
        return count
    def verify(self,anchor=None):
        prev='0'*64; n=0
        for r in self.db.execute('SELECT * FROM events ORDER BY seq'):
            n+=1
            try: h=digest({'seq':r['seq'],'org':r['org'],'request':r['request'],'body':json.loads(r['body']),'prev':r['prev']})
            except (ValueError,TypeError): return False
            if r['seq']!=n or r['prev']!=prev or r['hash']!=h: return False
            prev=h
        return anchor is None or anchor==(n,prev)
    def anchor(self):
        r=self.db.execute('SELECT seq,hash FROM events ORDER BY seq DESC LIMIT 1').fetchone()
        return tuple(r) if r else (0,'0'*64)
    def mine(self,org,min_samples=3):
        self.model(org); durations=collections.defaultdict(list); traces=[]
        for r in self.db.execute('SELECT body FROM events WHERE org=? ORDER BY seq',(org,)):
            for c in json.loads(r['body']).get('changes',[]):
                durations[(c['type'],c['before'],c['action'])].append(c['elapsed']); traces.append(c)
        ranked=sorted([{'type':k[0],'state':k[1],'action':k[2],'samples':len(v),'mean_seconds':sum(v)/len(v)} for k,v in durations.items() if len(v)>=min_samples],key=lambda x:-x['mean_seconds'])
        return {'observed_transitions':discover(traces),'slow_transitions':ranked}
