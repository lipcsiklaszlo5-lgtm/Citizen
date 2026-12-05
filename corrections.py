"""Append-only, whole-batch replacement. An approved correction is not factual verification."""
import hashlib,json
from citizen import canonical,digest,Rejected
from analyst import require,month
from mixed_metrics import extract


def init(data):
    data.db.execute('''CREATE TABLE IF NOT EXISTS analyst_source_bytes(
      org TEXT, id TEXT, raw BLOB NOT NULL, PRIMARY KEY(org,id))''')
    data.db.execute('''CREATE TABLE IF NOT EXISTS analyst_correction_proposals(
      org TEXT, id TEXT, body TEXT NOT NULL, raw BLOB NOT NULL, PRIMARY KEY(org,id))''')


def archive(data,org,bid,raw):
    row=data.db.execute('SELECT raw FROM analyst_source_bytes WHERE org=? AND id=?',(org,bid)).fetchone()
    if row: require(row[0]==raw,'source archive mismatch')
    else: data.db.execute('INSERT INTO analyst_source_bytes VALUES(?,?,?)',(org,bid,raw))


def batch(data,org,bid):
    row=data.db.execute('SELECT * FROM analyst_batches WHERE org=? AND id=?',(org,bid)).fetchone()
    require(row is not None,'unknown batch'); b=json.loads(row['body'])
    require(digest(b)==row['hash'] and b['period']==row['period'],'batch integrity')
    return row,b


def source(data,org,actor,bid):
    data.u._role(org,actor,{'coordinator','reviewer','director'})
    row,b=batch(data,org,bid)
    raw=data.db.execute('SELECT raw FROM analyst_source_bytes WHERE org=? AND id=?',(org,bid)).fetchone()
    if raw is not None: require(hashlib.sha256(raw[0]).hexdigest()==b['source_sha256'],'source archive integrity')
    return {'id':bid,'body':b,'recorded':row['recorded'],'raw':raw[0] if raw else None}


def history(data,org,period,now):
    """Use audit events, not mutable active flags, to derive the historical projection."""
    retired={}; entries=[]
    for r in data.db.execute("SELECT request,body FROM events WHERE org=? AND request LIKE 'analyst:correction:approved:%' ORDER BY seq",(org,)):
        e=json.loads(r['body'])
        if e['period']!=period or e['at']>now: continue
        old,b=batch(data,org,e['old']); new,n=batch(data,org,e['new'])
        require(e['kind']=='correction_approved' and r['request']=='analyst:correction:approved:'+e['proposal'] and old['hash']==e['old_hash'] and new['hash']==e['new_hash'] and old['period']==new['period']==period and old['recorded']<=e['at']==new['recorded'] and e['old'] not in retired and e['new'] not in retired,'correction history integrity')
        retired[e['old']]=e['new'];entries.append(e)
    return retired,entries


def reject_retired_source(data,org,period,sha):
    retired,_=history(data,org,period,2**63-1)
    for bid in retired:
        _,b=batch(data,org,bid)
        require(b['source_sha256']!=sha,'retired source cannot be reimported')


def require_current_clock(data,org,periods,now):
    # Historical reads are allowed, but new decisions must not bypass a later correction.
    for r in data.db.execute("SELECT body FROM events WHERE org=? AND request LIKE 'analyst:correction:approved:%'",(org,)):
        e=json.loads(r[0]);require(e['period'] not in periods or e['at']<=now,'decision predates a known correction')


class CorrectionOps:
    def __init__(self,data):
        self.data=data;self.db=data.db;self.k=data.k;self.u=data.u
        init(data)
    def _clock(self,org,period,now,strict=False):
        latest=self.db.execute('SELECT max(recorded) FROM analyst_batches WHERE org=? AND period=?',(org,period)).fetchone()[0]
        require(latest is None or (latest<now if strict else latest<=now),'correction cannot be backdated')
    def propose(self,org,actor,period,old_id,raw,suffix,reason,now):
        self.u._role(org,actor,{'coordinator'});self.u._time(now);month(period)
        require(isinstance(reason,str) and 0<len(reason.strip())<=500,'correction rationale required')
        require(isinstance(raw,bytes) and len(raw)<=2_000_000 and suffix in {'.csv','.xlsx','.docx','.pdf'},'replacement file limit/type')
        sha=hashlib.sha256(raw).hexdigest();rows,issues=extract(raw,suffix,org,period)
        require(rows and not issues,'replacement fails parsing')
        by={}
        for r in rows:
            require(r['metric'] not in by or by[r['metric']]==r['value'],'replacement has conflicting values');by[r['metric']]=r['value']
        b={'source_sha256':sha,'period':period,'rows':rows,'issues':[],'adapter':'mixed-metrics-v1'+suffix,'assertion_status':'unverified_import'}
        new_id=digest([org,period,sha,b['adapter']])
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');self._clock(org,period,now)
            old,ob=batch(self.data,org,old_id);require(old['period']==period,'period mismatch')
            retired,_=history(self.data,org,period,now);require(old_id not in retired,'source already retired')
            require(ob['source_sha256']!=sha,'unchanged source')
            require({r['metric'] for r in ob['rows']}<=set(by),'replacement omits old metrics')
            reject_retired_source(self.data,org,period,sha)
            require(not self.db.execute('SELECT 1 FROM analyst_batches WHERE org=? AND id=?',(org,new_id)).fetchone(),'replacement already imported')
            snap=self.data.snapshot(org,actor,period,now)
            p={'org':org,'period':period,'old':old_id,'old_hash':old['hash'],'new':new_id,'new_body':b,'snapshot_hash':digest(snap),'proposer':actor,'reason':reason.strip(),'created':now}
            pid=digest(p);existing=self.db.execute('SELECT body,raw FROM analyst_correction_proposals WHERE org=? AND id=?',(org,pid)).fetchone()
            if existing:require(digest(json.loads(existing['body']))==pid and existing['raw']==raw,'proposal integrity')
            else:
                self.db.execute('INSERT INTO analyst_correction_proposals VALUES(?,?,?,?)',(org,pid,canonical(p),raw))
                self.k._append(org,'analyst:correction:proposed:'+pid,{'kind':'correction_proposed','hash':pid,'actor':actor,'at':now})
            return pid
    def _proposal(self,org,pid):
        row=self.db.execute('SELECT body,raw FROM analyst_correction_proposals WHERE org=? AND id=?',(org,pid)).fetchone()
        require(row is not None,'unknown correction');p=json.loads(row['body'])
        require(digest(p)==pid and p['org']==org and hashlib.sha256(row['raw']).hexdigest()==p['new_body']['source_sha256'],'proposal integrity')
        return p,row['raw']
    def inspect(self,org,actor,pid):
        self.u._role(org,actor,{'coordinator','reviewer','director'});p,raw=self._proposal(org,pid)
        return {'proposal':p,'replacement_raw':raw,'old_source':source(self.data,org,actor,p['old'])}
    def approve(self,org,actor,pid,now):
        self.u._role(org,actor,{'reviewer'});self.u._time(now)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');p,raw=self._proposal(org,pid);period=p['period']
            require(actor!=p['proposer'] and now>=p['created'],'independent review/time')
            old_event=self.db.execute('SELECT body FROM events WHERE org=? AND request=?',(org,'analyst:correction:approved:'+pid)).fetchone()
            if old_event:
                e=json.loads(old_event[0]);require(now>=e['at'] and e['new']==p['new'],'approval retry integrity/time');history(self.data,org,period,now);return e['new']
            self._clock(org,period,now,strict=True)
            require(now>p['created'],'approval must follow proposal')
            require(digest(self.data.snapshot(org,actor,period,now))==p['snapshot_hash'],'stale correction')
            old,ob=batch(self.data,org,p['old']);require(old['hash']==p['old_hash'],'old source changed')
            reject_retired_source(self.data,org,period,p['new_body']['source_sha256'])
            new=p['new'];b=p['new_body'];h=digest(b)
            require(not self.db.execute('SELECT 1 FROM analyst_batches WHERE org=? AND id=?',(org,new)).fetchone(),'replacement already imported')
            self.db.execute('INSERT INTO analyst_batches VALUES(?,?,?,?,?,?)',(org,new,period,canonical(b),h,now));archive(self.data,org,new,raw)
            self.k._append(org,'analyst:batch:'+new,{'kind':'data_staging','hash':h,'actor':actor,'at':now})
            self.k._append(org,'analyst:correction:approved:'+pid,{'kind':'correction_approved','proposal':pid,'period':period,'old':p['old'],'new':new,'old_hash':p['old_hash'],'new_hash':h,'reviewer':actor,'at':now})
            return new

    def affected_reviews(self,org,actor,pid):
        """List strategic and analyst reviews using the retired batch; do not cancel real work."""
        self.u._role(org,actor,{'coordinator','reviewer','director'})
        p,_=self._proposal(org,pid)
        require(self.db.execute('SELECT 1 FROM events WHERE org=? AND request=?',(org,'analyst:correction:approved:'+pid)).fetchone(),'correction not approved')
        result=[]
        for table,field,kind in [('strategic_reviews','body','strategic'),('analyst_reviews','report','analyst')]:
            if not self.db.execute('SELECT 1 FROM sqlite_master WHERE type=\'table\' AND name=?',(table,)).fetchone():continue
            for row in self.db.execute(f'SELECT id,{field},incident FROM {table} WHERE org=?',(org,)):
                body=json.loads(row[field]);require(digest(body)==row['id'],'review integrity')
                inputs=body['inputs'] if kind=='strategic' else body
                if any(p['old_hash'] in inputs[key]['batches'] for key in ('current','previous')):
                    result.append({'id':row['id'],'kind':kind,'incident':row['incident'],'status':'recheck_queued_review' if row['incident'] else 'superseded_inputs'})
        return sorted(result,key=lambda r:(r['kind'],r['id']))
