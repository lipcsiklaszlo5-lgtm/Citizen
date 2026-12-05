"""V0.20: analyst -> explicit monthly scenarios -> bounded planner -> review.
No inference of causality, spending authority, or live municipal access.
"""
import json
from citizen import Rejected, canonical, digest
from analyst import BusinessAnalyst, require, prior
from economic import EconomicOps, plan, validate
from contract_ops import ContractOps

METRICS=('energy_cost','maintenance_cost','operating_cost','operating_budget','receivables')
HIST=('energy_cost','maintenance_cost','operating_cost')

def independent_check(model, result):
    """Independent ledger recomputation; checks feasibility, not optimality or true inputs."""
    validate(model)
    require(result['status']=='review_candidate' and result['model_hash']==digest(model) and result['payment_authorized'] is False,'not a reviewable plan')
    ledger=result['result']; ids=ledger['selected']; by={o['id']:o for o in model['options']}
    require(ids==sorted(set(ids)) and set(ids)<=set(by),'invalid selection')
    chosen=[by[i] for i in ids]; groups=[o['group'] for o in chosen if o['group']]
    require(len(groups)==len(set(groups)) and all(o['approved_candidate'] and o['service_unchanged'] for o in chosen),'policy')
    n=len(model['budgets']); hours=[0]*n
    costs={}; baseline={}; savings={}
    for i in range(n):
        hours[i]=sum(o['hours'][i] for o in chosen)
        require(hours[i]<=model['capacity'][i],'capacity')
    for s in ('normal','stress'):
        costs[s]=[]; baseline[s]=[]
        for i in range(n):
            b=model['protected'][s][i]+sum(v[i] for v in model['flexible'][s].values())
            baseline[s].append(b)
            residual={k:v[i] for k,v in model['flexible'][s].items()}
            for o in chosen: residual[o['bucket']]-=o['savings'][s][i]
            require(min(residual.values(),default=0)>=0,'overclaimed savings')
            amount=model['protected'][s][i]+sum(residual.values())+sum(o['cost'][i] for o in chosen)
            require(amount<=model['budgets'][i],'budget');costs[s].append(amount)
        savings[s]=sum(baseline[s])-sum(costs[s])
    expected={'selected':ids,'issues':[],'cost':costs,'baseline':baseline,'deficits':{s:[0]*n for s in costs},'net_savings':savings,'hours':hours,'receivables_excluded':model['receivables']}
    require(ledger==expected,'ledger mismatch');return True

class StrategicOps:
    def __init__(self,u):
        self.u=u;self.db=u.db;self.k=u.k
        self.a=BusinessAnalyst(u);ContractOps(u);self.e=EconomicOps(u)
        self.db.execute('''CREATE TABLE IF NOT EXISTS strategic_reviews(id TEXT PRIMARY KEY, org TEXT, body TEXT, proposer TEXT, created INTEGER, reviewer TEXT, incident TEXT)''')
    def _dossier(self,org,actor,period,assumptions,now):
        from corrections import require_current_clock
        require_current_clock(self.a.data,org,{period,prior(period)},now)
        r=self.a.report(org,actor,period,now); a=r['current']; b=r['previous']
        require(not any(s['issues'] or s['conflicts'] for s in (a,b)),'source quality review required')
        require(set(METRICS)<=set(a['facts']) and set(HIST)<=set(b['facts']),'missing monthly metrics')
        def v(s,k):return s['facts'][k]['value']
        require(set(assumptions)-{'learning'}=={'stress_pct','future_budgets','capacity','options','basis'},'assumptions fields')
        if 'learning' in assumptions:
            from continuous import ContinuousOps
            meta=assumptions['learning'];require(set(meta) in ({'base_options','contexts','reports'},{'base_options','contexts','reports','method'}),'learning metadata')
            opts,reports=ContinuousOps(self.u).calibrate(org,actor,period,meta['base_options'],meta['contexts'],now,method=meta.get('method','worst_v1'))
            require(opts==assumptions['options'] and reports==meta['reports'],'stale or modified calibration')
        pct=assumptions['stress_pct'];require(type(pct) is int and 0<=pct<=100,'stress range')
        require(isinstance(assumptions['basis'],str) and bool(assumptions['basis'].strip()),'scenario rationale required')
        require(isinstance(assumptions['future_budgets'],list) and len(assumptions['future_budgets'])==2 and all(type(x) is int and 0<=x<=v(a,'operating_budget') for x in assumptions['future_budgets']),'future budget exceeds imported ceiling')
        ids=[json.loads(row[0])['id'] for row in self.db.execute('SELECT body FROM svc_contract') if json.loads(row[0])['client']==org]
        contracts=self.e.contract_snapshot(org,actor,ids,now);reserve=sum(c['reserve_huf'] for c in contracts)
        def residual(s):
            x=v(s,'operating_cost')-v(s,'energy_cost')-v(s,'maintenance_cost')
            require(x>=0,'overlapping or inconsistent cost categories');return x
        # Cost model assumes the contract reserve belongs inside the nonflexible residual.
        # If not covered, abstain instead of double-counting or erasing an obligation.
        protected=residual(a);require(protected>=reserve,'contract reserve not covered by residual')
        stress=lambda x,y:(max(x,y)*(100+pct)+99)//100
        m={'mode':'sandbox','budgets':assumptions['future_budgets'],'capacity':assumptions['capacity'],
           'protected':{'normal':[protected]*2,'stress':[stress(protected,residual(b))]*2},
           'flexible':{s:{bucket:[v(a,metric) if s=='normal' else stress(v(a,metric),v(b,metric))]*2 for bucket,metric in [('energy','energy_cost'),('maintenance','maintenance_cost')]} for s in ('normal','stress')},
           'receivables':v(a,'receivables'),'options':assumptions['options']}
        p=plan(m)
        if p['status']=='review_candidate':independent_check(m,p)
        # Exclude mutable review-task counts and logical clock from source identity.
        # Identical financial evidence and assumptions yield one review even after dispatch.
        return {'org':org,'period':period,'inputs':{'current':a,'previous':b,'contracts':contracts},'findings':[f for f in r['findings'] if f['kind']!='operational_backlog_review'],'assumptions':assumptions,'model':m,'plan':p,'mode':'sandbox','input_status':'unverified_import','payment_authorized':False}
    def propose(self,org,actor,period,assumptions,now):
        self.u._role(org,actor,{'coordinator'});self.u._time(now)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');d=self._dossier(org,actor,period,assumptions,now);rid=digest(d)
            row=self.db.execute('SELECT body FROM strategic_reviews WHERE id=? AND org=?',(rid,org)).fetchone()
            if row:require(digest(json.loads(row[0]))==rid,'proposal integrity')
            else:
                self.db.execute('INSERT INTO strategic_reviews VALUES(?,?,?,?,?,NULL,NULL)',(rid,org,canonical(d),actor,now))
                self.k._append(org,'strategic:proposal:'+rid,{'kind':'strategic_proposal','hash':rid,'actor':actor,'at':now})
            return rid,d
    def approve_review(self,org,actor,rid,now):
        self.u._role(org,actor,{'reviewer'});self.u._time(now)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');row=self.db.execute('SELECT * FROM strategic_reviews WHERE org=? AND id=?',(org,rid)).fetchone()
            require(row is not None,'unknown proposal');d=json.loads(row['body']);require(digest(d)==rid and now>=row['created'],'proposal integrity/time')
            require(row['proposer']!=actor,'independent reviewer required')
            if row['incident']:return row['incident']
            current=self._dossier(org,actor,d['period'],d['assumptions'],now);require(digest(current)==rid,'stale proposal')
            independent_check(d['model'],d['plan'])
            require((org,'contract_review') in self.u.routes and self.u.routes[(org,'contract_review')][0]==org,'local review route required')
            iid=self.u._submit(org,actor,'contract:strategic:'+rid,['contract_review'],'restricted',now,'strategic_review')
            self.db.execute('UPDATE strategic_reviews SET reviewer=?,incident=? WHERE id=?',(actor,iid,rid));self.k._append(org,'strategic:review:'+rid,{'kind':'strategic_review','hash':rid,'actor':actor,'incident':iid,'at':now,'payment_authorized':False});return iid
