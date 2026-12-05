"""Lightweight Data Engineer + Business Analyst. Sandbox, evidence-first.
CSV staging; no autonomous policy changes or payments.
"""
import csv, io, re, json, hashlib
from datetime import date
from collections import defaultdict
from citizen import Rejected, canonical, digest
from economic import EconomicOps

# Explicit measurement contracts, not inferred semantic mappings.
UNITS={'energy_cost':'HUF','maintenance_cost':'HUF','operating_budget':'HUF',
       'operating_cost':'HUF','receivables':'HUF','waste_cases':'count',
       'security_required':'minute','security_verified':'minute'}
COLS={'org','period','metric','unit','value'}

def require(ok,msg):
    if not ok: raise Rejected(msg)

def month(p):
    require(isinstance(p,str) and re.fullmatch(r'\d{4}-\d{2}',p),'period format')
    try: return date.fromisoformat(p+'-01')
    except ValueError: raise Rejected('invalid period')

def prior(p):
    d=month(p); return f'{d.year-1:04d}-12' if d.month==1 else f'{d.year:04d}-{d.month-1:02d}'

class DataEngineer:
    def __init__(self,u):
        self.u=u; self.db=u.db; self.k=u.k
        self.db.execute('''CREATE TABLE IF NOT EXISTS analyst_batches(
          org TEXT, id TEXT, period TEXT, body TEXT, hash TEXT, recorded INTEGER,
          PRIMARY KEY(org,id))''')
        from corrections import init
        init(self)
    def ingest_csv(self,org,actor,period,raw,now):
        self.u._role(org,actor,{'coordinator'}); self.u._time(now); month(period)
        require(isinstance(raw,bytes) and len(raw)<=2_000_000,'file limit')
        sha=hashlib.sha256(raw).hexdigest()
        rows=[]; issues=[]
        try:
            text=raw.decode('utf-8-sig')
            # Explicit support for comma/semicolon/tab; no guess about number locale.
            dialect=csv.Sniffer().sniff(text.splitlines()[0],delimiters=',;\t')
            r=csv.DictReader(io.StringIO(text),dialect=dialect,strict=True)
            if not r.fieldnames or len(r.fieldnames)!=len(COLS) or set(r.fieldnames)!=COLS:
                raise ValueError('unsupported header')
            for i,row in enumerate(r,2):
                try:
                    require(set(row)==COLS and all(isinstance(v,str) for v in row.values()),'malformed row')
                    require(row['org']==org and row['period']==period,'scope or period mismatch')
                    m=row['metric']; require(m in UNITS and row['unit']==UNITS[m],'metric or unit mismatch')
                    v=row['value'].strip(); require(re.fullmatch(r'[0-9]{1,15}',v),'nonnegative integer required')
                    rows.append({'metric':m,'value':int(v),'unit':row['unit'],'row':i})
                except Rejected as e: issues.append({'row':i,'reason':str(e)})
            if not rows: issues.append({'row':0,'reason':'no usable records'})
        except (UnicodeError,csv.Error,ValueError,IndexError) as e:
            issues.append({'row':0,'reason':'unreadable CSV or unsupported schema'})
        body={'source_sha256':sha,'period':period,'rows':rows,'issues':issues,'adapter':'csv-v1','assertion_status':'unverified_import'}
        bid=digest([org,period,sha]); h=digest(body)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            old=self.db.execute('SELECT hash FROM analyst_batches WHERE org=? AND id=?',(org,bid)).fetchone()
            if old:
                require(old[0]==h,'batch integrity'); return bid
            from corrections import archive,reject_retired_source
            reject_retired_source(self,org,period,sha)
            self.db.execute('INSERT INTO analyst_batches VALUES(?,?,?,?,?,?)',(org,bid,period,canonical(body),h,now))
            archive(self,org,bid,raw)
            self.k._append(org,'analyst:batch:'+bid,{'kind':'data_staging','hash':h,'actor':actor,'at':now})
        return bid
    def ingest_document(self,org,actor,period,raw,suffix,now):
        from mixed_metrics import ingest_document
        from ocr_input import IMAGE_TYPES, is_scan, ingest
        self.u._role(org,actor,{'coordinator'}); self.u._time(now); month(period)
        require(isinstance(raw,bytes) and len(raw)<=2_000_000,'file limit')
        if suffix in IMAGE_TYPES or (suffix=='.pdf' and is_scan(raw)):
            return ingest(self,org,actor,period,raw,suffix,now)
        return ingest_document(self,org,actor,period,raw,suffix,now)
    def snapshot(self,org,actor,period,now):
        self.u._role(org,actor,{'coordinator','reviewer','director'}); self.u._time(now); month(period)
        from corrections import history
        retired,corrections=history(self,org,period,now)
        values=defaultdict(lambda:defaultdict(list)); problems=[]; batches=[]
        for r in self.db.execute('SELECT * FROM analyst_batches WHERE org=? AND period=? AND recorded<=? ORDER BY id',(org,period,now)):
            b=json.loads(r['body']);require(digest(b)==r['hash'],'batch integrity')
            if r['id'] in retired:continue
            batches.append(r['hash']);problems.extend({'source':b['source_sha256'],**i} for i in b['issues'])
            for item in b['rows']:
                values[item['metric']][item['value']].append({'sha256':b['source_sha256'],'row':item['row'],**({'locator':item['locator']} if 'locator' in item else {})})
        facts={}; conflicts={}; duplicates=0
        for m,v in sorted(values.items()):
            duplicates+=sum(len(s)-1 for s in v.values())
            if len(v)!=1: conflicts[m]=[{'value':n,'sources':s} for n,s in sorted(v.items())];continue
            n,s=next(iter(v.items())); facts[m]={'value':n,'unit':UNITS[m],'sources':s,'status':'unverified_import'}
        return {'org':org,'period':period,'batches':batches,'facts':facts,'conflicts':conflicts,'issues':problems,'duplicates':duplicates,'missing':sorted(set(UNITS)-set(values)),**({'corrections':corrections} if corrections else {})}

class BusinessAnalyst:
    def __init__(self,u):
        self.u=u; self.db=u.db; self.k=u.k; self.data=DataEngineer(u)
        self.db.execute('CREATE TABLE IF NOT EXISTS analyst_reviews(id TEXT PRIMARY KEY, org TEXT, report TEXT, incident TEXT)')
    def report(self,org,actor,period,now):
        self.u._role(org,actor,{'coordinator','reviewer','director'}); self.u._time(now)
        a=self.data.snapshot(org,actor,period,now); b=self.data.snapshot(org,actor,prior(period),now)
        notes=[]
        def add(kind,**x): notes.append({'kind':kind,'review_only':True,**x})
        def val(s,m):
            return s['facts'][m]['value'] if not s['issues'] and m in s['facts'] else None
        if a['issues'] or a['conflicts'] or b['issues'] or b['conflicts']:
            add('data_quality_review',current_errors=len(a['issues']),current_conflicts=sorted(a['conflicts']),prior_errors=len(b['issues']),prior_conflicts=sorted(b['conflicts']))
        for m in ('energy_cost','maintenance_cost','receivables','waste_cases'):
            cur,old=val(a,m),val(b,m)
            if cur is not None and old is not None and old>0 and cur*100>=old*120:
                add('increase_review',metric=m,current=cur,previous=old,delta=cur-old,threshold_pct=20,confidence='unverified_inputs')
        cost,budget=val(a,'operating_cost'),val(a,'operating_budget')
        if cost is not None and budget is not None and cost>budget:
            add('budget_review',difference_huf=cost-budget,confidence='unverified_inputs')
        required,verified=val(a,'security_required'),val(a,'security_verified')
        if required is not None and verified is not None and required!=verified:
            add('security_coverage_review',difference_minutes=required-verified,confidence='unverified_inputs')
        # Actual kernel records, destination scope only. Current-state view, not period KPI.
        jobs=self.db.execute('SELECT state,due,created,changed FROM urban_jobs WHERE org=?',(org,)).fetchall()
        require(all(j['created']<=now and j['changed']<=now for j in jobs),'current state is newer than analysis clock')
        overdue=sum(j['state']!='closed' and j['due']<now for j in jobs)
        if overdue: add('operational_backlog_review',open_overdue=overdue)
        contracts=[]
        if self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='svc_contract'").fetchone():
            ids=[json.loads(r[0])['id'] for r in self.db.execute('SELECT body FROM svc_contract') if json.loads(r[0])['client']==org]
            contracts=EconomicOps(self.u).contract_snapshot(org,actor,ids,now)
            # No worker identities or source documents exposed in analyst output.
            if any(c['review_required'] for c in contracts): add('contract_reconciliation_review',count=sum(c['review_required'] for c in contracts),reserve_huf=sum(c['reserve_huf'] for c in contracts))
        return {'org':org,'period':period,'as_of':now,'current':a,'previous':b,'findings':notes,'current_ops':{'jobs':len(jobs),'open_overdue':overdue,'contract_count':len(contracts),'reserve_huf':sum(c['reserve_huf'] for c in contracts)},'payment_authorized':False,'mode':'sandbox'}
    def queue_finance_review(self,org,actor,report_hash,period,now):
        self.u._role(org,actor,{'coordinator'});self.u._time(now)
        # Explicit request by authorized coordinator; only existing approved route.
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            old=self.db.execute('SELECT report,incident FROM analyst_reviews WHERE id=? AND org=?',(report_hash,org)).fetchone()
            if old:
                saved=json.loads(old[0]);require(digest(saved)==report_hash and saved['period']==period,'review integrity');return old[1]
            from corrections import require_current_clock
            require_current_clock(self.data,org,{period,prior(period)},now)
            r=self.report(org,actor,period,now);require(digest(r)==report_hash,'stale report')
            require((org,'contract_review') in self.u.routes,'no configured analyst review route')
            require(any(f['kind'] in {'budget_review','contract_reconciliation_review','security_coverage_review'} or (f['kind']=='increase_review' and f['metric']!='waste_cases') for f in r['findings']),'no finance finding')
            iid=self.u._submit(org,actor,'contract:analyst:'+report_hash,['contract_review'],'restricted',now,'analyst_review')
            self.db.execute('INSERT INTO analyst_reviews VALUES(?,?,?,?)',(report_hash,org,canonical(r),iid));self.k._append(org,'analyst:review:'+report_hash,{'kind':'analyst_review','hash':report_hash,'incident':iid,'actor':actor,'at':now});return iid
