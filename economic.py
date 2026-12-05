"""Bounded, scenario-based municipal budget planning. Synthetic decision support only.
Integer HUF; two or more explicitly budgeted periods, no automatic expenditure.
"""
from itertools import combinations
from statistics import median_low
import json
from citizen import Rejected, digest, canonical
from contract_ops import charge


def require(ok, msg):
    if not ok: raise Rejected(msg)

def nat(x): return type(x) is int and x >= 0

def validate(model):
    require(set(model)=={'mode','budgets','capacity','protected','flexible','options','receivables'},'model fields')
    require(model['mode']=='sandbox','sandbox only')
    b=model['budgets']; n=len(b)
    require(2<=n<=12 and all(nat(x) for x in b),'budgets')
    def vector(v):return isinstance(v,list) and len(v)==n and all(nat(x) for x in v)
    require(vector(model['capacity']) and nat(model['receivables']),'capacity/receivables')
    require(set(model['protected'])==set(model['flexible'])=={'normal','stress'},'scenarios')
    for s in ('normal','stress'):
        require(vector(model['protected'][s]),'protected cost')
        require(isinstance(model['flexible'][s],dict) and all(vector(v) for v in model['flexible'][s].values()),'flexible cost')
    require(set(model['flexible']['normal'])==set(model['flexible']['stress']),'bucket mismatch')
    require(all(model['protected']['stress'][i]>=model['protected']['normal'][i] for i in range(n)),'stress protected')
    require(all(model['flexible']['stress'][b][i]>=model['flexible']['normal'][b][i] for b in model['flexible']['normal'] for i in range(n)),'stress flexible')
    opts=model['options'];require(isinstance(opts,list) and len(opts)<=12,'bounded option search')
    ids=set()
    for o in opts:
        require(set(o)=={'id','bucket','cost','hours','savings','group','approved_candidate','service_unchanged'},'option fields')
        require(isinstance(o['id'],str) and o['id'] and o['id'] not in ids,'option identity');ids.add(o['id'])
        require(o['bucket'] in model['flexible']['normal'] and vector(o['cost']) and vector(o['hours']),'option costs')
        require(isinstance(o['group'],str) and type(o['approved_candidate']) is bool and type(o['service_unchanged']) is bool,'option policy')
        require(set(o['savings'])=={'normal','stress'} and all(vector(v) for v in o['savings'].values()),'option savings')
        require(all(o['savings']['stress'][i]<=o['savings']['normal'][i] for i in range(n)),'optimistic stress savings')
        implementation=[i for i,c in enumerate(o['cost']) if c or o['hours'][i]]
        require(bool(implementation) and all(not o['savings'][s][i] for i in range(max(implementation)+1) for s in o['savings']),'savings before completion')
    return n

def evaluate(m,selected):
    n=len(m['budgets']); lookup={o['id']:o for o in m['options']}; issues=[]
    require(len(set(selected))==len(selected) and all(i in lookup for i in selected),'unknown/duplicate option')
    opts=[lookup[i] for i in selected]
    if any(not o['approved_candidate'] or not o['service_unchanged'] for o in opts):issues.append('service_or_policy')
    groups=[o['group'] for o in opts if o['group']]
    if len(set(groups))!=len(groups):issues.append('exclusive_options')
    hours=[sum(o['hours'][i] for o in opts) for i in range(n)]
    if any(h>c for h,c in zip(hours,m['capacity'])):issues.append('capacity')
    cost={}; baseline={}; deficits={}; net={}
    for s in ('normal','stress'):
        baseline[s]=[m['protected'][s][i]+sum(v[i] for v in m['flexible'][s].values()) for i in range(n)]
        cost[s]=[]
        for i in range(n):
            v=m['protected'][s][i]+sum(o['cost'][i] for o in opts)
            for b,values in m['flexible'][s].items():
                saved=sum(o['savings'][s][i] for o in opts if o['bucket']==b)
                if saved>values[i]:issues.append('double_counted_savings')
                v+=values[i]-saved
            cost[s].append(v)
        deficits[s]=[max(0,c-b) for c,b in zip(cost[s],m['budgets'])]
        if any(deficits[s]):issues.append('budget')
        net[s]=sum(baseline[s])-sum(cost[s])
    return {'selected':sorted(selected),'issues':sorted(set(issues)),'cost':cost,'baseline':baseline,'deficits':deficits,'net_savings':net,'hours':hours,'receivables_excluded':m['receivables']}

def plan(m):
    validate(m);ids=sorted(o['id'] for o in m['options']);base=evaluate(m,[]);best=None;count=0
    for k in range(len(ids)+1):
        for picked in combinations(ids,k):
            r=evaluate(m,picked);count+=1
            if r['issues']:continue
            score=(min(r['net_savings'].values()),r['net_savings']['normal'],-sum(r['hours']))
            if best is None or score>best[0]:best=(score,r)
    result=best[1] if best else base
    return {'status':'review_candidate' if best else 'no_feasible_plan','model_hash':digest(m),'evaluated':count,'result':result,'payment_authorized':False}

def verify(m,p):
    # Recalculate aggregate ledger and limits from model; not a proof of optimality or true inputs.
    validate(m);require(p['model_hash']==digest(m) and p['payment_authorized'] is False,'stale or unauthorized plan')
    require(p['status']=='review_candidate','no feasible plan')
    r=evaluate(m,p['result']['selected']);require(not r['issues'] and r==p['result'],'invalid plan ledger')
    return True

class EconomicOps:
    def __init__(self,u):
        self.u=u;self.k=u.k;self.db=u.db
        self.db.execute('CREATE TABLE IF NOT EXISTS economic_reviews(id TEXT PRIMARY KEY, org TEXT, body TEXT, incident TEXT)')
    def contract_snapshot(self,org,actor,contract_ids,now):
        self.u._role(org,actor,{'coordinator','reviewer','director'});self.u._time(now)
        require(len(set(contract_ids))==len(contract_ids),'duplicate contract')
        out=[]
        for cid in sorted(contract_ids):
            row=self.db.execute('SELECT body,hash FROM svc_contract WHERE id=?',(cid,)).fetchone();require(row is not None,'missing contract')
            c=json.loads(row[0]);require(c['client']==org and digest(c)==row[1],'contract scope/integrity')
            invoice=self.db.execute('SELECT result FROM svc_invoice WHERE contract=?',(cid,)).fetchone()
            # Keep full contractual exposure even if coverage or amount is disputed.
            expected=charge(sum(w['end']-w['start'] for w in c['windows']),c['rate'])
            r=json.loads(invoice[0]) if invoice else None
            out.append({'id':cid,'contract_hash':row[1],'invoice_hash':digest(r) if r else None,'reserve_huf':max(expected,r['invoice_amount_huf'] if r else 0),'review_required':not r or r['status']=='review_required'})
        return out
    def meter_snapshot(self,facility,org,actor,mid,week,now):
        self.u._role(org,actor,{'coordinator','reviewer','director'});self.u._time(now)
        require(facility.db is self.db and (org,mid) in facility.meters and type(week) is int and week>=4 and week*10080<=now,'meter scope/time')
        rows=self.db.execute('SELECT week,value,source FROM facility_readings WHERE org=? AND meter=? AND week BETWEEN ? AND ? ORDER BY week',(org,mid,week-4,week)).fetchall()
        require(len(rows)==5,'missing meter history');latest=self.db.execute('SELECT max(week) FROM facility_readings WHERE org=? AND meter=? AND week<=?',(org,mid,now//10080)).fetchone()[0]
        require(latest==week and now//10080-week<=1,'stale meter history');deltas=[b[1]-a[1] for a,b in zip(rows,rows[1:])];require(all(x>=0 for x in deltas),'meter reset')
        price=facility.meters[(org,mid)][2] # caller explicitly configures HUF per unit in sandbox
        return {'meter':mid,'reading_hash':digest([list(r) for r in rows]),'tariff':price,'normal_week_huf':median_low(deltas)*price,'stress_week_huf':max(deltas)*price}
    def review(self,org,actor,m,p,contract_ids,snapshot,now,*,facility=None,meters=()):
        self.u._role(org,actor,{'coordinator'});self.u._time(now)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');require(self.contract_snapshot(org,actor,contract_ids,now)==snapshot,'stale contract snapshot')
            all_ids={json.loads(r[0])['id'] for r in self.db.execute('SELECT body FROM svc_contract') if json.loads(r[0])['client']==org}
            require(set(contract_ids)==all_ids,'incomplete contract scope')
            require(len({x['snapshot']['meter'] for x in meters})==len(meters),'duplicate meter')
            meter_cost={'normal':{},'stress':{}}
            for x in meters:
                current=self.meter_snapshot(facility,org,actor,x['snapshot']['meter'],x['week'],now)
                require(current==x['snapshot'],'stale meter snapshot')
                for sc in meter_cost:
                    meter_cost[sc][x['bucket']]=meter_cost[sc].get(x['bucket'],0)+current[sc+'_week_huf']
            for sc,buckets in meter_cost.items():
                require(all(b in m['flexible'][sc] and m['flexible'][sc][b][0]>=v for b,v in buckets.items()),'unreserved meter cost')
            reserve=sum(r['reserve_huf'] for r in snapshot)
            require(all(m['protected'][s][0]>=reserve for s in ('normal','stress')),'unreserved contractual exposure')
            verify(m,p);rid=digest([org,m,p,snapshot,list(meters)]);old=self.db.execute('SELECT incident FROM economic_reviews WHERE id=?',(rid,)).fetchone()
            if old:return old[0]
            # Existing restricted finance review route; no execution of investment or payment.
            iid=self.u._submit(org,actor,'contract:economic:'+rid,['contract_review'],'restricted',now,'economic_plan_review')
            self.db.execute('INSERT INTO economic_reviews VALUES(?,?,?,?)',(rid,org,canonical({'model':m,'plan':p,'contracts':snapshot,'meters':list(meters)}),iid));self.k._append(org,'economic:review:'+rid,{'kind':'economic_review','hash':rid,'incident':iid,'actor':actor,'at':now});return iid
