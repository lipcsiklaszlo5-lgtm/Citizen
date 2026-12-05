"""CPU-only daily forecasts and scoped, audited advisory tasks. No LLM or network."""
from dataclasses import dataclass
from datetime import date, timedelta
import math
import numpy as np
from citizen import Rejected, canonical, digest

MODELS=('last','weekly','median_week','ridge')
H=7
@dataclass(frozen=True)
class Series:
    org:str
    site:str
    metric:str
    unit:str
    start:date
    values:tuple
    def __post_init__(self):
        if not all(isinstance(x,str) and x.strip() for x in (self.org,self.site,self.metric,self.unit)):raise ValueError('metadata')
        if not isinstance(self.start,date):raise ValueError('start')
        if any(x is not None and (isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or x<0) for x in self.values):raise ValueError('invalid measurement')
    def history(self,origin):
        if not 0<=origin<=len(self.values):raise ValueError('origin')
        return np.array([np.nan if x is None else x for x in self.values[:origin]],dtype=float)

def features(t):
    t=np.asarray(t,dtype=float)
    return np.column_stack([np.ones(len(t)),t/84,np.sin(2*np.pi*t/7),np.cos(2*np.pi*t/7)])

def predict(s,origin,model):
    if model not in MODELS:raise ValueError('model')
    y=s.history(origin); observed=np.flatnonzero(np.isfinite(y))
    if len(observed)<28 or origin-1-observed[-1]>2 or np.isfinite(y[-28:]).sum()<24:raise ValueError('insufficient or stale data')
    future=np.arange(origin,origin+H)
    if model=='last':p=np.repeat(y[observed[-1]],H)
    elif model in ('weekly','median_week'):
        p=[]
        for t in future:
            vals=[y[t-k*7] for k in range(1,5) if 0<=t-k*7<origin and np.isfinite(y[t-k*7])]
            p.append((vals[0] if model=='weekly' else np.median(vals)) if vals else np.nanmedian(y[-28:]))
    else:
        idx=observed[observed>=origin-84]; x=features(idx-origin); target=y[idx]
        reg=np.diag([0.,.5,.1,.1]); beta=np.linalg.solve(x.T@x+reg,x.T@target)
        p=features(future-origin)@beta
    return np.maximum(0,np.asarray(p,dtype=float))

def observed(s,o):return np.array([np.nan if x is None else x for x in s.values[o:o+H]],dtype=float)

def errors(s,origins,model):
    out=[]
    for o in origins:
        try:p=predict(s,o,model)
        except ValueError:continue
        a=observed(s,o)
        if len(a)==H and np.all(np.isfinite(a)):out.append(np.abs(a-p))
    return np.array(out).reshape(-1,H)

@dataclass(frozen=True)
class Fitted:
    model:str
    calibrated_through:int
    widths:tuple
    validation_mae:dict
    calibration_count:int
    calibration_hash:str

def series_hash(s,o):
    return digest([s.org,s.site,s.metric,s.unit,s.start.isoformat(),list(s.values[:o])])

def fit(s,selection_end=112,calibration_end=161):
    if not 63<=selection_end<calibration_end<=len(s.values):raise ValueError('split')
    scores={}
    for m in MODELS:
        e=errors(s,range(selection_end-35,selection_end-H+1),m)
        if len(e)<15:raise ValueError('insufficient validation')
        scores[m]=float(e.mean())
    chosen=min(MODELS,key=lambda m:scores[m]); e=errors(s,range(selection_end,calibration_end-H+1),chosen)
    if len(e)<25:raise ValueError('insufficient calibration')
    # Empirical per-horizon error bands; serial dependence means no formal coverage guarantee.
    k=min(len(e)-1,math.ceil((len(e)+1)*.9)-1); widths=np.sort(e,axis=0)[k]
    return Fitted(chosen,calibration_end,tuple(float(x) for x in widths),scores,len(e),series_hash(s,calibration_end))

def forecast(s,f,o):
    if o<f.calibrated_through:raise ValueError('pre-calibration forecast')
    if f.calibration_hash!=series_hash(s,f.calibrated_through):raise ValueError('calibration provenance mismatch')
    p=predict(s,o,f.model); w=np.asarray(f.widths)
    return {'as_of':(s.start+timedelta(days=o-1)).isoformat(),'dates':[(s.start+timedelta(days=o+i)).isoformat() for i in range(H)],'point':p.tolist(),'low':np.maximum(0,p-w).tolist(),'high':(p+w).tolist(),'model':f.model,'unit':s.unit,'history_hash':series_hash(s,o)}

def reliability(s,f,o):
    # Latch on any seven-day window with four breaches since calibration.
    # Recalibration must be deliberate; no silent resume. Only causal forecasts.
    window=[]; first=None
    for t in range(f.calibrated_through,o):
        flag=None
        if s.values[t] is not None:
            try:
                p=forecast(s,f,t);flag=int(not p['low'][0]<=s.values[t]<=p['high'][0])
            except ValueError:pass
        window=(window+[flag])[-7:]
        if sum(x==1 for x in window)>=4 and first is None:first=t+1
    checked=sum(x is not None for x in window);breaches=sum(x==1 for x in window)
    return {'checked':checked,'breaches':breaches,'state':'suspended' if first is not None else 'insufficient_monitoring' if checked<4 else 'usable','first_suspension_origin':first}

def advice(s,f,o,*,weekly_limit=None,daily_limit=None):
    """Forecast threshold risks, not authorizations. Thresholds supplied by policy."""
    r=forecast(s,f,o); out=[]; r['reliability']=reliability(s,f,o)
    if r['reliability']['state']!='usable':
        return r,[{'kind':'forecast_review','level':'review','monitor':r['reliability']}]
    for kind,limit,point,upper in [('weekly_capacity_or_budget',weekly_limit,sum(r['point']),sum(r['high'])),('daily_capacity',daily_limit,max(r['point']),max(r['high']))]:
        if limit is None:continue
        if not math.isfinite(limit) or limit<=0:raise ValueError('limit')
        if upper>limit:out.append({'kind':kind,'level':'expected' if point>limit else 'possible','point':point,'upper_scenario':upper,'limit':limit})
    # One-step retrospective anomaly: current observed day never used to forecast itself.
    if o>f.calibrated_through and s.values[o-1] is not None:
        prev=forecast(s,f,o-1); actual=s.values[o-1]
        if actual>prev['high'][0] or actual<prev['low'][0]:out.append({'kind':'measurement_anomaly','level':'review','observed':actual,'expected':prev['point'][0],'low':prev['low'][0],'high':prev['high'][0]})
    return r,out

class PredictionOps:
    """Only generates review tasks; actor IDs assumed authenticated by caller."""
    def __init__(self,k,policies):
        self.k=k;self.db=k.db;self.policies=policies
        self.db.execute('CREATE TABLE IF NOT EXISTS prediction_tasks(org TEXT,id TEXT,site TEXT,metric TEXT,asof TEXT,kind TEXT,owner TEXT,state TEXT,body TEXT,PRIMARY KEY(org,id))')
    def publish(self,org,actor,s,f,o,now):
        if self.k._actor(org,actor)!='coordinator' or s.org!=org:raise Rejected('scope')
        policy=self.policies.get((org,s.site,s.metric))
        if policy is None or policy['unit']!=s.unit:raise Rejected('unconfigured series')
        owner=policy['owner']
        if self.k._actor(org,owner)!='reviewer':raise Rejected('owner')
        r,alerts=advice(s,f,o,weekly_limit=policy.get('weekly_limit'),daily_limit=policy.get('daily_limit'))
        ids=[]
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            for a in alerts:
                tid=digest([org,s.site,s.metric,r['as_of'],a['kind']]); body={'forecast':r,'alert':a,'owner':owner,'actor':actor,'site':s.site,'metric':s.metric}; raw=canonical(body)
                old=self.db.execute('SELECT body FROM prediction_tasks WHERE org=? AND id=?',(org,tid)).fetchone()
                if old:
                    if old['body']!=raw:raise Rejected('revision requires review')
                else:
                    self.db.execute('INSERT INTO prediction_tasks VALUES(?,?,?,?,?,?,?,?,?)',(org,tid,s.site,s.metric,r['as_of'],a['kind'],owner,'open',raw))
                    self.k._append(org,'prediction:'+tid,{'kind':'prediction_advisory','task':tid,'body':body,'at':now})
                ids.append(tid)
        return ids
    def inbox(self,org,actor):
        role=self.k._actor(org,actor)
        if role not in ('reviewer','coordinator','director'):raise Rejected('role')
        return [dict(r) for r in self.db.execute('SELECT * FROM prediction_tasks WHERE org=? AND (owner=? OR ? IN (\'coordinator\',\'director\')) ORDER BY id',(org,actor,role))]
