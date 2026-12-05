"""Urban operations center: scoped routing, shared capacity, audited lifecycle.
Trusted caller identity and policy provisioning; no emergency dispatch or equipment control.
Time is an integer logical minute, supplied by a trusted clock in production.
"""
import json
from citizen import Rejected, canonical, digest

class UrbanOps:
    def __init__(self,k,routes,resources,*,center='dispatch',shared_sites=(),duration_estimates=None):
        self.k=k; self.db=k.db; self.center=center
        # category -> (destination, required resource skill, priority, SLA minutes)
        self.routes={key:tuple(v) for key,v in routes.items()}
        self.shared_sites=frozenset(shared_sites)
        self.duration_estimates=dict(duration_estimates or {})
        if any(type(v)!=int or not 1<=v<=1440 for v in self.duration_estimates.values()):raise Rejected('invalid duration estimate')
        self.resources={key:(v[0],frozenset(v[1]),frozenset(v[2])) for key,v in resources.items()}
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS urban_incidents(id TEXT PRIMARY KEY,src TEXT,external TEXT,body TEXT,created INTEGER,UNIQUE(src,external));
        CREATE TABLE IF NOT EXISTS urban_jobs(id TEXT PRIMARY KEY,incident TEXT REFERENCES urban_incidents(id),org TEXT,category TEXT,skill TEXT,priority INTEGER,due INTEGER,created INTEGER,state TEXT,resource TEXT,changed INTEGER,accepted_by TEXT,evidence TEXT);
        CREATE TABLE IF NOT EXISTS urban_dependencies(job TEXT REFERENCES urban_jobs(id),requires TEXT REFERENCES urban_jobs(id),PRIMARY KEY(job,requires));
        CREATE UNIQUE INDEX IF NOT EXISTS urban_resource_busy ON urban_jobs(resource) WHERE state IN ('offered','active');
        CREATE TABLE IF NOT EXISTS urban_overdue(job TEXT PRIMARY KEY REFERENCES urban_jobs(id));
        CREATE TABLE IF NOT EXISTS urban_policy(id INTEGER PRIMARY KEY CHECK(id=1),hash TEXT);
        ''')
        policy=digest([center,sorted(self.shared_sites),sorted((a,b,list(v)) for (a,b),v in self.routes.items()),sorted((key,v[0],sorted(v[1]),sorted(v[2])) for key,v in self.resources.items())])
        if self.duration_estimates:policy=digest([policy, self.duration_estimates])
        with self.db:
            old=self.db.execute('SELECT hash FROM urban_policy WHERE id=1').fetchone()
            if old and old[0]!=policy:raise Rejected('policy change requires migration')
            if not old:
                self.k.model(center)
                for (src,cat),(dst,skill,p,sla) in self.routes.items():
                    self.k.model(src);self.k.model(dst)
                    if type(p)!=int or not 1<=p<=5 or type(sla)!=int or sla<=0 or not skill:raise Rejected('route policy')
                for owner,skills,allowed in self.resources.values():
                    self.k.model(owner)
                    for org in allowed:self.k.model(org)
                    if not skills or owner not in allowed:raise Rejected('resource policy')
                self.db.execute('INSERT INTO urban_policy VALUES(1,?)',(policy,))
                self.k._append(center,'urban:policy:'+policy,{'kind':'urban_policy','hash':policy})
    def _role(self,org,actor,roles):
        if self.k._actor(org,actor) not in roles:raise Rejected('urban role denied')
    def _time(self,now):
        if type(now)!=int or now<0:raise Rejected('invalid time')
    def _job(self,tid):
        r=self.db.execute('SELECT * FROM urban_jobs WHERE id=?',(tid,)).fetchone()
        if not r:raise Rejected('unknown job')
        return dict(r)
    def _emit(self,org,action,tid,body):
        return self.k._append(org,'urban:'+action+':'+tid,{'kind':'urban_'+action,'job':tid,**body})
    def _submit(self,src,actor,external,categories,site,now,origin):
        self._time(now)
        if not isinstance(external,str) or not external.strip() or not isinstance(site,str) or not site.strip() or not isinstance(categories,(list,tuple)) or not categories:raise Rejected('incident fields')
        # Categories ordered by dependency: each step depends on the previous step.
        routes=[]
        for cat in categories:
            r=self.routes.get((src,cat))
            if r is None:raise Rejected('route not allowed')
            routes.append(r)
        body={'categories':list(categories),'site':site,'origin':origin,'actor':actor}
        iid=digest([src,external]);old=self.db.execute('SELECT body FROM urban_incidents WHERE id=?',(iid,)).fetchone()
        if old:
            if old[0]!=canonical(body):raise Rejected('incident collision')
            return iid
        self.db.execute('INSERT INTO urban_incidents VALUES(?,?,?,?,?)',(iid,src,external,canonical(body),now))
        self._emit(src,'incident',iid,{'body':body,'at':now})
        prev=None
        for i,(cat,(dst,skill,p,sla)) in enumerate(zip(categories,routes)):
            tid=digest([iid,i]);self.db.execute('INSERT INTO urban_jobs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(tid,iid,dst,cat,skill,p,now+sla,now,'queued',None,now,None,None))
            if prev:self.db.execute('INSERT INTO urban_dependencies VALUES(?,?)',(tid,prev))
            self._emit(dst,'routed',tid,{'category':cat,'priority':p,'due':now+sla,'at':now})
            prev=tid
        return iid
    def report(self,src,actor,external,categories,site,now):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');self._role(src,actor,{'coordinator'})
            if external.startswith(('prediction:','evidence:','dispatch:','facility:','security:','contract:')) or any(isinstance(c,str) and (c.startswith(('prediction_','evidence_','security_','municipal_','contract_')) or c in ('consumption_review','meter_gap_review','meter_reset_review','budget_review','obligation_review')) for c in categories):raise Rejected('reserved source')
            return self._submit(src,actor,external,categories,site,now,'manual')
    def from_prediction(self,src,actor,task,now):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');self._role(src,actor,{'coordinator'})
            row=self.db.execute('SELECT * FROM prediction_tasks WHERE org=? AND id=?',(src,task)).fetchone()
            if not row or row['state']!='open':raise Rejected('unknown prediction advisory')
            body=json.loads(row['body']); kind=body['alert']['kind']
            if row['kind']!=kind or (kind!='forecast_review' and body['forecast']['reliability']['state']!='usable'):raise Rejected('prediction not usable')
            return self._submit(src,actor,'prediction:'+task,['prediction_'+kind],row['site'],now,'prediction')
    def from_evidence(self,src,actor,task,now):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');self._role(src,actor,{'coordinator'})
            row=self.db.execute('SELECT * FROM city_reviews WHERE org=? AND id=?',(src,task)).fetchone()
            if not row or row['state'] not in ('open','assigned'):raise Rejected('inactive review')
            return self._submit(src,actor,'evidence:'+task,['evidence_'+row['reason']],'restricted',now,'evidence')
    def _source_current(self,j):
        src,external,body=self.db.execute('SELECT src,external,body FROM urban_incidents WHERE id=?',(j['incident'],)).fetchone()
        origin=json.loads(body)['origin']
        if origin=='evidence':
            r=self.db.execute('SELECT state FROM city_reviews WHERE org=? AND id=?',(src,external.split(':',1)[1])).fetchone()
            return bool(r and r[0] in ('open','assigned'))
        if origin=='prediction':
            r=self.db.execute('SELECT state FROM prediction_tasks WHERE org=? AND id=?',(src,external.split(':',1)[1])).fetchone()
            return bool(r and r[0]=='open')
        return True
    def _ready(self,j,now):
        return self._source_current(j) and j['created']<=now and not self.db.execute("SELECT 1 FROM urban_dependencies d JOIN urban_jobs p ON p.id=d.requires WHERE d.job=? AND p.state!='closed'",(j['id'],)).fetchone()
    def offer(self,actor,now,*,strategy='priority'):
        """Offer (not execute) compatible resources; priority then due date then age.
        FIFO is only a comparison strategy, not an optimal scheduling claim."""
        self._time(now)
        if strategy not in ('priority','fifo','optimized'):raise Rejected('strategy')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');self._role(self.center,actor,{'coordinator'})
            order='priority DESC,due,created,id' if strategy=='priority' else 'created,id'
            jobs=[dict(r) for r in self.db.execute("SELECT * FROM urban_jobs WHERE state='queued' ORDER BY "+order)]
            busy={r[0] for r in self.db.execute("SELECT resource FROM urban_jobs WHERE state IN ('offered','active')")}
            out=[]
            if strategy=='optimized':
                if len(busy)==len(self.resources):return []
                from optimization import plan
                jobs=[j for j in jobs if j['created']<=now and self._source_current(j)]
                occupied={j['resource']:(j['id'],max(now+1,j['changed']+self.duration_estimates.get(j['category'],15))) for j in self.db.execute("SELECT * FROM urban_jobs WHERE state IN ('offered','active')")}
                if any(j['category'] not in self.duration_estimates for j in jobs):raise Rejected('missing configured duration estimate')
                deps={j['id']:[r[0] for r in self.db.execute("SELECT p.id FROM urban_dependencies d JOIN urban_jobs p ON p.id=d.requires WHERE d.job=? AND p.state!='closed'",(j['id'],))] for j in jobs}
                selected,summary=plan(jobs,self.resources,occupied,deps,self.duration_estimates,now)
                for tid,r in selected:
                    j=self._job(tid)
                    if not self._ready(j,now) or r in busy or j['skill'] not in self.resources[r][1] or j['org'] not in self.resources[r][2]:raise Rejected('optimizer safety gate')
                    self.db.execute("UPDATE urban_jobs SET state='offered',resource=?,changed=? WHERE id=?",(r,now,tid));busy.add(r)
                    self._emit(j['org'],'offer',tid,{'resource':r,'at':now,'planning_policy':summary['policy']});out.append((tid,r))
                return out
            for j in jobs:
                if not self._ready(j,now):continue
                candidates=[r for r,(owner,skills,allowed) in self.resources.items() if r not in busy and j['skill'] in skills and j['org'] in allowed]
                if not candidates:continue
                # Prefer dedicated resources, preserve flexible pool where possible.
                r=min(candidates,key=lambda x:(len(self.resources[x][2]),len(self.resources[x][1]),x))
                self.db.execute("UPDATE urban_jobs SET state='offered',resource=?,changed=? WHERE id=?",(r,now,j['id']));busy.add(r)
                self._emit(j['org'],'offer',j['id'],{'resource':r,'at':now});out.append((j['id'],r))
            return out
    def accept(self,org,actor,tid,now):
        self._time(now)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');self._role(org,actor,{'coordinator'});j=self._job(tid)
            if j['org']!=org or j['state']!='offered' or now<j['changed'] or not self._source_current(j):raise Rejected('accept denied')
            self.db.execute("UPDATE urban_jobs SET state='active',accepted_by=?,changed=? WHERE id=?",(actor,now,tid));self._emit(org,'accept',tid,{'actor':actor,'at':now})
    def close(self,org,actor,tid,evidence,now):
        self._time(now)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');self._role(org,actor,{'reviewer'});j=self._job(tid)
            if j['org']!=org or j['state']!='active' or now<j['changed'] or actor==j['accepted_by'] or not isinstance(evidence,str) or not evidence.strip():raise Rejected('close denied')
            self.db.execute("UPDATE urban_jobs SET state='closed',evidence=?,changed=? WHERE id=?",(evidence,now,tid));self._emit(org,'close',tid,{'actor':actor,'evidence':evidence,'at':now})
    def withdraw_stale(self,actor,now):
        # Only unstarted work can be withdrawn automatically. Active work requires review.
        self._time(now)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');self._role(self.center,actor,{'coordinator'});out=[]
            for row in self.db.execute("SELECT * FROM urban_jobs WHERE state IN ('queued','offered') AND changed<=?",(now,)).fetchall():
                j=dict(row)
                if not self._source_current(j):
                    self.db.execute("UPDATE urban_jobs SET state='withdrawn',changed=? WHERE id=?",(now,j['id']));self._emit(j['org'],'withdraw',j['id'],{'at':now});out.append(j['id'])
            return out
    def overdue(self,actor,now):
        self._time(now)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');self._role(self.center,actor,{'coordinator'});out=[]
            for j in self.db.execute("SELECT * FROM urban_jobs WHERE state NOT IN ('closed','withdrawn') AND due<? AND id NOT IN (SELECT job FROM urban_overdue)",(now,)).fetchall():
                self.db.execute('INSERT INTO urban_overdue VALUES(?)',(j['id'],));self._emit(j['org'],'overdue',j['id'],{'at':now,'due':j['due']});out.append(j['id'])
            return out
    def inbox(self,org,actor):
        self._role(org,actor,{'coordinator','reviewer','director'})
        # No source body, document contents, or financial data exposed.
        return [dict(r) for r in self.db.execute('SELECT id,category,priority,due,state,resource,changed FROM urban_jobs WHERE org=? ORDER BY priority DESC,due,id',(org,))]
    def detail(self,org,actor,tid):
        self._role(org,actor,{'coordinator','reviewer','director'});j=self._job(tid)
        if j['org']!=org:raise Rejected('detail denied')
        src,body=self.db.execute('SELECT src,body FROM urban_incidents WHERE id=?',(j['incident'],)).fetchone();b=json.loads(body)
        return {key:j[key] for key in ('id','category','priority','due','state','resource')} | {'site':b['site'] if src==org or (src,org,b['site']) in self.shared_sites else None,'origin':b['origin']}
    def overview(self,actor,orgs,now):
        self._time(now)
        for org in orgs:self._role(org,actor,{'director'})
        return {org:{'states':{r[0]:r[1] for r in self.db.execute('SELECT state,count(*) FROM urban_jobs WHERE org=? GROUP BY state',(org,))},'overdue':self.db.execute("SELECT count(*) FROM urban_jobs WHERE org=? AND state NOT IN ('closed','withdrawn') AND due<?",(org,now)).fetchone()[0]} for org in sorted(set(orgs))}
