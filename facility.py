"""Weekly facility intelligence. Advisory only; no physical control or compliance certification."""
from statistics import median
from citizen import Rejected, digest, canonical
import json, math

KINDS=('consumption_review','meter_gap_review','meter_reset_review','budget_review','obligation_review')
class FacilityOps:
    def __init__(self,urban,meters,obligations):
        self.u=urban; self.k=urban.k; self.db=urban.db
        # meters: (org,id) -> (site,unit,price_minor,weekly_budget_minor,min_delta)
        self.meters={k:tuple(v) for k,v in meters.items()}
        self.obligations={k:tuple(v) for k,v in obligations.items()}
        for (org,mid),(site,unit,price,budget,floor) in self.meters.items():
            self.k.model(org)
            if not site or not unit or any(type(v)!=int or v<=0 for v in (price,budget,floor)):raise Rejected('meter policy')
        for (org,oid),(site,due,lead) in self.obligations.items():
            self.k.model(org)
            if not site or type(due)!=int or type(lead)!=int or due<0 or lead<0:raise Rejected('obligation policy')
        self.db.executescript('''CREATE TABLE IF NOT EXISTS facility_policy(id INTEGER PRIMARY KEY,hash TEXT);
        CREATE TABLE IF NOT EXISTS facility_readings(org TEXT,meter TEXT,week INTEGER,value INTEGER,source TEXT,PRIMARY KEY(org,meter,week));
        CREATE TABLE IF NOT EXISTS facility_alerts(org TEXT,id TEXT,site TEXT,kind TEXT,body TEXT,incident TEXT,PRIMARY KEY(org,id));''')
        h=digest([sorted((list(k),v) for k,v in self.meters.items()),sorted((list(k),v) for k,v in self.obligations.items())])
        with self.db:
            old=self.db.execute('SELECT hash FROM facility_policy WHERE id=1').fetchone()
            if old and old[0]!=h:raise Rejected('facility policy migration required')
            if not old:
                self.db.execute('INSERT INTO facility_policy VALUES(1,?)',(h,));self.k._append(urban.center,'facility:policy:'+h,{'kind':'facility_policy','hash':h})
    def record(self,org,actor,mid,week,value,source,now):
        self.u._time(now);self.u._role(org,actor,{'coordinator'})
        if (org,mid) not in self.meters or type(week)!=int or week<0 or week*10080>now or type(value)!=int or not 0<=value<=10**12 or not isinstance(source,str) or not source.strip():raise Rejected('reading fields')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE'); old=self.db.execute('SELECT value,source FROM facility_readings WHERE org=? AND meter=? AND week=?',(org,mid,week)).fetchone()
            if old:
                if tuple(old)!=(value,source):raise Rejected('conflicting reading requires correction review')
                return False
            self.db.execute('INSERT INTO facility_readings VALUES(?,?,?,?,?)',(org,mid,week,value,source))
            self.k._append(org,'facility:reading:'+digest([mid,week]),{'kind':'facility_reading','meter':mid,'week':week,'value':value,'source':source,'actor':actor,'at':now});return True
    def _alert(self,org,actor,site,subject,period,kind,details,now):
        aid=digest([org,subject,period,kind]); old=self.db.execute('SELECT incident FROM facility_alerts WHERE org=? AND id=?',(org,aid)).fetchone()
        if old:return aid
        body={'subject':subject,'period':period,'details':details,'actor':actor,'at':now}
        iid=self.u._submit(org,actor,'facility:'+aid,[kind],site,now,'facility')
        self.db.execute('INSERT INTO facility_alerts VALUES(?,?,?,?,?,?)',(org,aid,site,kind,canonical(body),iid));self.k._append(org,'facility:alert:'+aid,{'kind':kind,'id':aid,'body':body,'incident':iid});return aid
    def assess(self,org,actor,mid,week,now):
        self.u._role(org,actor,{'coordinator'});self.u._time(now)
        if (org,mid) not in self.meters or type(week)!=int or week<1 or week*10080>now:raise Rejected('assessment scope/time')
        site,unit,price,budget,floor=self.meters[(org,mid)]
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            rows=self.db.execute('SELECT week,value,source FROM facility_readings WHERE org=? AND meter=? AND week BETWEEN ? AND ? ORDER BY week',(org,mid,max(0,week-9),week)).fetchall()
            data={r['week']:r['value'] for r in rows}; result={'week':week,'unit':unit,'status':'unknown','consumption':None,'cost_minor':None,'baseline':None,'alerts':[]}
            def emit(kind,details):result['alerts'].append(self._alert(org,actor,site,mid,week,kind,{'reading_hash':digest([list(r) for r in rows]),**details},now))
            if week not in data or week-1 not in data:emit('meter_gap_review',{});return result
            actual=data[week]-data[week-1]
            if actual<0:emit('meter_reset_review',{});return result
            result.update(status='measured',consumption=actual,cost_minor=actual*price)
            hist=[data[t]-data[t-1] for t in range(week-8,week) if t in data and t-1 in data and data[t]>=data[t-1]]
            if len(hist)>=6:
                center=median(hist);mad=median(abs(x-center) for x in hist);limit=max(floor,4.5*1.4826*mad,.25*center)
                result['baseline']=center;result['threshold']=limit
                if actual-center>limit:emit('consumption_review',{'actual':actual,'baseline':center,'threshold':limit})
            if actual*price>budget:emit('budget_review',{'cost_minor':actual*price,'budget_minor':budget})
            return result
    def scan_obligations(self,org,actor,week,now):
        self.u._role(org,actor,{'coordinator'});self.u._time(now)
        if type(week)!=int or week<0 or week*10080>now:raise Rejected('week')
        out=[]
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            for (owner,oid),(site,due,lead) in sorted(self.obligations.items()):
                if owner==org and week>=due-lead:out.append(self._alert(org,actor,site,oid,due,'obligation_review',{'due_week':due,'lead_weeks':lead},now))
        return out
    def inbox(self,org,actor):
        self.u._role(org,actor,{'coordinator','reviewer','director'})
        return [dict(r) for r in self.db.execute('SELECT id,site,kind,body,incident FROM facility_alerts WHERE org=? ORDER BY id',(org,))]
