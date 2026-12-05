"""V0.21: measured outcomes -> conservative, scoped calibration of strategic options.
All attestations and CSV sources remain sandbox assertions, not proof of causal impact.
No automatic activation or expenditure. One isolated intervention per outcome.
"""
import json, copy
from citizen import digest, canonical, Rejected
from analyst import DataEngineer, require, month

BUCKET={'energy':'energy_cost','maintenance':'maintenance_cost'}
MIN_SAMPLES=3
MAX_AGE=12 # months

def ix(p):
    d=month(p);return d.year*12+d.month-1

def next_period(p,n):
    i=ix(p)+n;return f'{i//12:04d}-{i%12+1:02d}'

def nat(v):return type(v) is int and v>=0

def label(v):return isinstance(v,str) and 0<len(v.strip())<=500

def fact(data,org,actor,p,metric,now):
    s=data.snapshot(org,actor,p,now)
    require(not s['issues'] and not s['conflicts'] and metric in s['facts'],'missing or disputed outcome evidence')
    return {'period':p,'metric':metric,'value':s['facts'][metric]['value'],'snapshot_hash':digest(s),'sources':s['facts'][metric]['sources']}

def policy(samples):
    """Integer basis points, downward-only gross savings and upward-only cost.
    No extrapolation across organizations, intervention versions, or contexts."""
    if len(samples)<MIN_SAMPLES:return {'state':'insufficient_evidence','savings_bp':10000,'cost_bp':10000}
    ratios=[max(0,min(10000,s['observed_gross']*10000//s['expected_gross'])) for s in samples]
    costs=[max(10000,(s['actual_cost']*10000+s['expected_cost']-1)//s['expected_cost']) for s in samples]
    # Worst observed realization is a conservative heuristic, not a statistical guarantee.
    return {'state':'calibrated' if min(ratios)>0 else 'adverse_outcome','savings_bp':min(ratios),'cost_bp':max(costs)}


METHODS=('worst_v1','adaptive_v2')

def adaptive_policy(samples):
    """Ordered, confirmed samples only. Recent-weighted, bounded shrinkage.
    A sustained observed shift is a diagnostic, not a prediction of a new regime.
    The calling layer retains all adverse/invalid evidence gates.
    """
    if len(samples)<MIN_SAMPLES:
        return {'state':'insufficient_evidence','savings_bp':10000,'cost_bp':10000,'shift':'insufficient_evidence'}
    ratios=[max(0,s['observed_gross']*10000//s['expected_gross']) for s in samples]
    costs=[(s['actual_cost']*10000+s['expected_cost']-1)//s['expected_cost'] for s in samples]
    # Detect persistent direction in TWO recent observations relative to two older ones.
    shift='none'; prior=2; n=min(5,len(samples))
    if len(samples)>=4:
        old_r,new_r=ratios[-4:-2],ratios[-2:];old_c,new_c=costs[-4:-2],costs[-2:]
        down=max(new_r)+1500<=min(old_r) or min(new_c)>=max(old_c)+1500
        up=min(new_r)>=max(old_r)+1500 or max(new_c)+1500<=min(old_c)
        if down or up:
            shift='mixed' if down and up else 'deteriorating' if down else 'improving'
            n=2;prior=0 if down else 2
    weights=[2**i for i in range(n)];den=sum(weights)+prior
    gross=(sum(w*x for w,x in zip(weights,[min(10000,x) for x in ratios[-n:]]))+prior*10000)//den
    cost=(sum(w*x for w,x in zip(weights,[max(10000,x) for x in costs[-n:]]))+prior*10000+den-1)//den
    return {'state':'calibrated','savings_bp':min(10000,gross),'cost_bp':max(10000,cost),'shift':shift}

class ContinuousOps:
    def __init__(self,u):
        self.u=u;self.db=u.db;self.k=u.k;self.data=DataEngineer(u)
        self.db.execute('''CREATE TABLE IF NOT EXISTS continuous_trials(
            id TEXT PRIMARY KEY, org TEXT NOT NULL, period TEXT NOT NULL, bucket TEXT NOT NULL,
            registration TEXT NOT NULL, registration_hash TEXT NOT NULL,
            outcome TEXT, outcome_hash TEXT, UNIQUE(org,period,bucket))''')
    def _trial(self,org,tid):
        r=self.db.execute('SELECT * FROM continuous_trials WHERE org=? AND id=?',(org,tid)).fetchone()
        require(r is not None,'unknown trial');a=json.loads(r['registration']);require(digest(a)==r['registration_hash']==tid,'registration integrity')
        b=json.loads(r['outcome']) if r['outcome'] else None
        if b is not None:require(digest(b)==r['outcome_hash'],'outcome integrity')
        return a,b
    def register(self,org,actor,rid,context,actual_cost,evidence,now,*,comparison_huf,comparison_evidence):
        self.u._role(org,actor,{'coordinator'});self.u._time(now)
        require(label(context) and label(evidence) and nat(actual_cost) and nat(comparison_huf) and label(comparison_evidence),'implementation assertion fields')
        from strategic import independent_check
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            r=self.db.execute('SELECT * FROM strategic_reviews WHERE org=? AND id=?',(org,rid)).fetchone()
            require(r is not None and r['incident'] and r['reviewer'],'approved review required')
            d=json.loads(r['body']);require(digest(d)==rid,'proposal integrity');independent_check(d['model'],d['plan'])
            j=self.db.execute('SELECT * FROM urban_jobs WHERE incident=?',(r['incident'],)).fetchall()
            require(len(j)==1 and j[0]['state']=='closed' and j[0]['changed']<=now,'completed review required')
            # Completion of a review is NOT completion of an intervention.
            # Separate implementation assertion, with cost and evidence, must be recorded.
            ids=d['plan']['result']['selected'];require(len(ids)==1,'isolated intervention required')
            o=next(x for x in d['model']['options'] if x['id']==ids[0]);bucket=o['bucket'];metric=BUCKET[bucket]
            base_o=next((x for x in d['assumptions'].get('learning',{}).get('base_options',[]) if x['id']==o['id']),o)
            if 'learning' in d['assumptions']:require(d['assumptions']['learning']['contexts'][o['id']]==context,'intervention context mismatch')
            expected=base_o['savings']['normal'][1];cost=sum(base_o['cost']);require(expected>0 and cost>0,'nonzero cost/savings required')
            post=next_period(d['period'],2)
            before=fact(self.data,org,actor,d['period'],metric,now)
            require(before['snapshot_hash']==digest(d['inputs']['current']),'changed baseline')
            reg={'org':org,'proposal':rid,'context':context,'option':o['id'],'bucket':bucket,'before':before,'post_period':post,'expected_gross':expected,'expected_cost':cost,'actual_cost':actual_cost,'implementation_evidence':evidence,'comparison_huf':comparison_huf,'comparison_evidence':comparison_evidence,'actor':actor,'registered':now,'mode':'sandbox'}
            tid=digest(reg)
            old=self.db.execute('SELECT id FROM continuous_trials WHERE org=? AND period=? AND bucket=?',(org,post,bucket)).fetchone()
            if old:
                require(old[0]==tid,'overlapping outcome window');self._trial(org,tid);return tid
            require(not self.db.execute('SELECT 1 FROM analyst_batches WHERE org=? AND period=?',(org,post)).fetchone(),'outcome already available')
            self.db.execute('INSERT INTO continuous_trials VALUES(?,?,?,?,?,?,NULL,NULL)',(tid,org,post,bucket,canonical(reg),tid))
            self.k._append(org,'continuous:register:'+tid,{'kind':'implementation_assertion','hash':tid,'actor':actor,'at':now});return tid
    def confirm(self,org,actor,tid,comparison_huf,comparison_evidence,service_unchanged,now):
        self.u._role(org,actor,{'reviewer'});self.u._time(now)
        require(nat(comparison_huf) and label(comparison_evidence) and type(service_unchanged) is bool,'comparison assertion fields')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');a,b=self._trial(org,tid)
            require(actor!=a['actor'] and now>a['registered'],'independent outcome review required')
            require((comparison_huf,comparison_evidence)==(a['comparison_huf'],a['comparison_evidence']),'comparison changed after registration')
            if b:
                require(now>=b['confirmed'],'outcome not yet confirmed at requested time')
                require((b['comparison_huf'],b['comparison_evidence'],b['service_unchanged'],b['reviewer'])==(comparison_huf,comparison_evidence,service_unchanged,actor),'outcome already confirmed');return b
            require(fact(self.data,org,actor,a['before']['period'],a['before']['metric'],now)==a['before'],'baseline changed')
            after=fact(self.data,org,actor,a['post_period'],a['before']['metric'],now)
            # Source must have arrived after registration, not a retrospective selection.
            earliest=self.db.execute('SELECT min(recorded) FROM analyst_batches WHERE org=? AND period=?',(org,a['post_period'])).fetchone()[0]
            require(earliest is not None and earliest>a['registered'],'outcome not prospective')
            gross=comparison_huf-after['value']
            b={'trial':tid,'after':after,'comparison_huf':comparison_huf,'comparison_evidence':comparison_evidence,'service_unchanged':service_unchanged,'observed_gross':gross,'observed_net':gross-a['actual_cost'],'reviewer':actor,'confirmed':now,'causal_claim':False,'mode':'sandbox'}
            h=digest(b);self.db.execute('UPDATE continuous_trials SET outcome=?,outcome_hash=? WHERE id=?',(canonical(b),h,tid))
            self.k._append(org,'continuous:outcome:'+tid,{'kind':'reviewed_outcome','hash':h,'actor':actor,'at':now});return b
    def calibrate(self,org,actor,period,options,contexts,now,*,method="worst_v1"):
        require(method in METHODS,"unknown calibration method")
        self.u._role(org,actor,{'coordinator','reviewer','director'});self.u._time(now);p=ix(period)
        require(isinstance(contexts,dict) and set(contexts)=={o['id'] for o in options} and all(label(c) for c in contexts.values()),'explicit contexts required')
        out=copy.deepcopy(options);reports=[]
        rows=self.db.execute('SELECT id FROM continuous_trials WHERE org=? AND outcome IS NOT NULL ORDER BY period,id',(org,)).fetchall()
        for o in out:
            eligible=[];invalid=[];adverse=False
            for row in rows:
                a,b=self._trial(org,row[0])
                if (a['option'],a['bucket'],a['context'])!=(o['id'],o['bucket'],contexts[o['id']]):continue
                if not (0<=p-ix(a['post_period'])<=MAX_AGE and b['confirmed']<=now):continue
                try:
                    require(fact(self.data,org,actor,a['before']['period'],a['before']['metric'],now)==a['before'],'changed baseline')
                    require(fact(self.data,org,actor,a['post_period'],a['before']['metric'],now)==b['after'],'changed outcome')
                except Rejected:
                    invalid.append(row[0]);continue
                adverse|=not b['service_unchanged'] or b['observed_net']<=0
                eligible.append({'id':row[0],'outcome_hash':digest(b),'observed_gross':b['observed_gross'],'expected_gross':a['expected_gross'],'actual_cost':a['actual_cost'],'expected_cost':a['expected_cost']})
            r=policy(eligible) if method=="worst_v1" else adaptive_policy(eligible)
            if invalid or adverse:
                r['state']='blocked_evidence' if invalid else 'adverse_outcome';o['approved_candidate']=False
            elif r['state']=='calibrated':
                for sc in o['savings']:o['savings'][sc]=[v*r['savings_bp']//10000 for v in o['savings'][sc]]
                o['cost']=[(v*r['cost_bp']+9999)//10000 for v in o['cost']]
            reports.append({'id':o['id'],'context':contexts[o['id']],**r,'samples':eligible,'invalid':invalid})
        return out,reports
    def prepare(self,org,actor,period,assumptions,contexts,now,*,method="worst_v1"):
        require('learning' not in assumptions,'already calibrated')
        a=copy.deepcopy(assumptions);opts,reports=self.calibrate(org,actor,period,a['options'],contexts,now,method=method)
        a['learning']={'base_options':a['options'],'contexts':copy.deepcopy(contexts),'reports':reports};a['options']=opts
        if method!='worst_v1':a['learning']['method']=method
        return a
