"""Unified city coordination and auditable, scoped operational feedback.
No automatic certification of upstream evidence, forecast or physical repair.
"""
import json
from citizen import Rejected, digest

class UnifiedCity:
    def __init__(self, urban):
        self.u=urban; self.k=urban.k; self.db=urban.db
        self.db.execute('''CREATE TABLE IF NOT EXISTS unified_receipts(
            incident TEXT PRIMARY KEY REFERENCES urban_incidents(id),
            snapshot TEXT NOT NULL, recorded INTEGER NOT NULL)''')
    def reconcile(self, org, actor, now):
        """Record completed operational work, never mark upstream assertions true."""
        self.u._time(now)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');self.u._role(org,actor,{'reviewer'})
            out=[]
            for i in self.db.execute('SELECT * FROM urban_incidents WHERE src=? AND created<=? ORDER BY id',(org,now)).fetchall():
                jobs=[dict(j) for j in self.db.execute('SELECT * FROM urban_jobs WHERE incident=? ORDER BY id',(i['id'],))]
                if not jobs or any(j['state']!='closed' or not j['evidence'] or j['changed']>now for j in jobs):continue
                if self.db.execute('SELECT 1 FROM unified_receipts WHERE incident=?',(i['id'],)).fetchone():continue
                body=json.loads(i['body'])
                # A superseded or withdrawn source is not equivalent to resolved evidence.
                current=all(self.u._source_current(j) for j in jobs)
                snapshot={'incident':i['id'],'origin':body['origin'],'source_current_at_receipt':current,'operation':'work_completed','upstream_resolution':'not_certified','jobs':len(jobs),'completed_at':max(j['changed'] for j in jobs),'evidence_digest':digest([(j['id'],j['evidence'],j['changed']) for j in jobs])}
                self.db.execute('INSERT INTO unified_receipts VALUES(?,?,?)',(i['id'],json.dumps(snapshot,sort_keys=True),now));self.k._append(org,'unified:receipt:'+i['id'],{'kind':'unified_work_receipt','actor':actor,'at':now,'snapshot':snapshot});out.append(snapshot)
            return out
    def receipts(self,org,actor):
        self.u._role(org,actor,{'reviewer','director'})
        return [json.loads(r[0]) for r in self.db.execute('SELECT r.snapshot FROM unified_receipts r JOIN urban_incidents i ON i.id=r.incident WHERE i.src=? ORDER BY r.incident',(org,))]
    def overview(self,actor,orgs,now):
        """Aggregate only organizations the director can access. No raw evidence."""
        orgs=sorted(set(orgs)); self.u._time(now)
        result=self.u.overview(actor,orgs,now)
        for org in orgs:
            origins={}
            for r in self.db.execute('SELECT i.body, j.state, j.due, j.changed FROM urban_incidents i JOIN urban_jobs j ON j.incident=i.id WHERE i.src=? AND j.created<=?',(org,now)):
                origin=json.loads(r[0])['origin']; c=origins.setdefault(origin,{'jobs':0,'closed':0,'late_closed':0}); c['jobs']+=1;c['closed']+=r[1]=='closed';c['late_closed']+=r[1]=='closed' and r[3]>r[2]
            # Cross-org work counts only if authorized as director of receiving orgs too.
            # Source receipts are deliberately not raw receiving-org job data.
            for r in self.db.execute('SELECT DISTINCT j.org FROM urban_incidents i JOIN urban_jobs j ON j.incident=i.id WHERE i.src=?',(org,)):
                self.u._role(r[0],actor,{'director'})
            result[org]['source_origins']=origins;result[org]['work_receipts']=len(self.receipts(org,actor))
        return result
