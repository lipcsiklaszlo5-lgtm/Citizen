"""Municipal dispatch, trusted authenticated intake adapter required.
No emergency dispatch, surveillance or person scoring. Raw report text stays at center.
"""
import re, json, unicodedata
from citizen import Rejected, canonical, digest

def norm(s):
    return ' '.join(re.findall(r'[a-z0-9]+', ''.join(c for c in unicodedata.normalize('NFKD',s.lower()) if not unicodedata.combining(c))))

def matches(text, phrase):
    return ' '+norm(phrase)+' ' in ' '+text+' '

class Dispatch:
    def __init__(self,urban,*,sources,sites,rules,approved_texts=None,window=120):
        self.u=urban;self.k=urban.k;self.db=urban.db;self.center=urban.center
        self.sources=frozenset(sources);self.sites={s:frozenset(a) for s,a in sites.items()}
        self.rules={c:tuple(v) for c,v in rules.items()};self.window=window
        self.approved={norm(t):cat for cat,phrases in (approved_texts or {}).items() for t in phrases}
        if any(c not in self.rules or not t for t,c in self.approved.items()):raise Rejected('approved text policy')
        if type(window)!=int or window<=0 or not self.sources or not self.sites or not self.rules:raise Rejected('dispatch policy')
        for s in self.sources:self.k.model(s)
        self.u._role(self.center,'dispatch_service',{'coordinator'})
        for c,(phrases,steps) in self.rules.items():
            if not phrases or not steps or any(not norm(p) for p in phrases) or any((self.center,s) not in urban.routes or s.startswith(('prediction_','evidence_')) for s in steps):raise Rejected('dispatch route')
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS dispatch_policy(id INTEGER PRIMARY KEY CHECK(id=1),hash TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS dispatch_cases(id TEXT PRIMARY KEY,site TEXT NOT NULL,asset TEXT NOT NULL,category TEXT NOT NULL,episode TEXT,created INTEGER NOT NULL,incident TEXT NOT NULL REFERENCES urban_incidents(id));
        CREATE UNIQUE INDEX IF NOT EXISTS dispatch_episode ON dispatch_cases(site,asset,category,episode) WHERE episode IS NOT NULL;
        CREATE INDEX IF NOT EXISTS dispatch_candidates ON dispatch_cases(site,asset,category,created);
        CREATE TABLE IF NOT EXISTS dispatch_reports(id TEXT PRIMARY KEY,src TEXT NOT NULL,body TEXT NOT NULL,fingerprint TEXT NOT NULL,created INTEGER NOT NULL,category TEXT,state TEXT NOT NULL,reason TEXT NOT NULL,case_id TEXT REFERENCES dispatch_cases(id));
        ''')
        h=digest([sorted(self.sources),sorted((s,sorted(a)) for s,a in self.sites.items()),self.rules,self.approved,window])
        with self.db:
            old=self.db.execute('SELECT hash FROM dispatch_policy').fetchone()
            if old and old[0]!=h:raise Rejected('dispatch policy changed')
            if not old:
                self.db.execute('INSERT INTO dispatch_policy VALUES(1,?)',(h,));self.k._append(self.center,'dispatch:policy:'+h,{'kind':'dispatch_policy','hash':h})
    def _emit(self,op,rid,body):self.k._append(self.center,'dispatch:'+op+':'+rid,{'kind':'dispatch_'+op,'report':rid,**body})
    def classify(self,text):
        t=norm(text)
        # Narrow lexical classifier; explicitly not a comprehensive hazard detector.
        if any(matches(t,p) for p in ('tuz','tuzeset','gazszag','eletveszely','serult','baleset','azonnali veszely','szikrazik','fust','fuldoklik','leszakadt vezetek')):return None,'hazard_review'
        if t in ('nem vilagit a lampa','a lampa nem vilagit') and self.approved.get(t)=='lighting' and '?' not in text:return 'lighting','classified'
        if '?' in text or any(matches(t,p) for p in ('nem','nincs','nem biztos','talan','megszunt','megjavitottak','megjavitva','teves riasztas','korabban','volt','gyanuja','gyanus','allitolag','lehet')):return None,'uncertain_text'
        hits=[c for c,(phrases,_) in self.rules.items() if any(matches(t,p) for p in phrases)]
        if len(hits)==1:return hits[0], 'classified' if self.approved.get(t)==hits[0] else 'unapproved_text'
        return None,'multiple_categories' if hits else 'unknown_category'
    def _open(self,cid):
        return bool(self.db.execute("SELECT 1 FROM dispatch_cases c JOIN urban_jobs j ON j.incident=c.incident WHERE c.id=? AND j.state NOT IN ('closed','withdrawn')",(cid,)).fetchone())
    def _candidates(self,site,asset,category,now):
        return [r[0] for r in self.db.execute('SELECT id FROM dispatch_cases WHERE site=? AND asset=? AND category=? AND created BETWEEN ? AND ? ORDER BY id',(site,asset,category,max(0,now-self.window),now)) if self._open(r[0])]
    def _set(self,rid,state,reason,cid=None):
        self.db.execute('UPDATE dispatch_reports SET state=?,reason=?,case_id=? WHERE id=?',(state,reason,cid,rid))
        return {'id':rid,'state':state,'reason':reason,'case_id':cid}
    def _route(self,rid,b,cat,actor,now):
        self.u._role(self.center,actor,{'coordinator'})
        cid=digest(['dispatch_case',rid]);iid=self.u._submit(self.center,actor,'dispatch:'+cid,self.rules[cat][1],b['site'],now,'dispatch')
        self.db.execute('INSERT INTO dispatch_cases VALUES(?,?,?,?,?,?,?)',(cid,b['site'],b['asset'],cat,b['episode'],now,iid))
        return self._set(rid,'routed','new_case',cid)
    def _result(self,r):return {k:r[k] for k in ('id','state','reason','case_id')}
    def ingest(self,src,actor,external,text,site,asset,now,*,episode=None):
        # episode is a verified upstream incident identity, NOT a user-entered guess.
        self.u._time(now)
        if src not in self.sources or any(not isinstance(x,str) or not x.strip() for x in (external,text,site,asset)) or len(text)>8000 or (episode is not None and (not isinstance(episode,str) or not episode.strip())):raise Rejected('report fields')
        b=dict(text=text,site=site,asset=asset,episode=episode,actor=actor);fp=digest(b);rid=digest([src,external]);cat,reason=self.classify(text)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');self.u._role(src,actor,{'coordinator'})
            old=self.db.execute('SELECT * FROM dispatch_reports WHERE id=?',(rid,)).fetchone()
            if old:
                if old['fingerprint']!=fp:raise Rejected('report collision')
                return self._result(old)
            self.db.execute('INSERT INTO dispatch_reports VALUES(?,?,?,?,?,?,?,?,?)',(rid,src,canonical(b),fp,now,cat,'review',reason,None))
            self._emit('intake',rid,{'source':src,'fingerprint':fp,'at':now})
            if not cat or reason!='classified':out=self._set(rid,'review',reason)
            elif asset not in self.sites.get(site,()):out=self._set(rid,'review','unknown_asset')
            else:
                exact=self.db.execute('SELECT id,created FROM dispatch_cases WHERE site=? AND asset=? AND category=? AND episode=?',(site,asset,cat,episode)).fetchone() if episode else None
                if exact:
                    out=self._set(rid,'linked','verified_episode',exact['id']) if self._open(exact['id']) and exact['created']<=now else self._set(rid,'review','closed_or_future_episode')
                elif self._candidates(site,asset,cat,now):out=self._set(rid,'review','possible_duplicate')
                else:out=self._route(rid,b,cat,'dispatch_service',now)
            self._emit('decision',rid,{**out,'at':now});return out
    def review(self,actor,rid,now,*,category=None,link=None,note):
        self.u._time(now)
        if not isinstance(note,str) or not note.strip():raise Rejected('review evidence required')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');self.u._role(self.center,actor,{'reviewer'})
            r=self.db.execute('SELECT * FROM dispatch_reports WHERE id=?',(rid,)).fetchone()
            if not r or r['state']!='review' or now<r['created']:raise Rejected('review not pending')
            b=json.loads(r['body']);cat=category or r['category']
            if r['reason']=='hazard_review':raise Rejected('outside routine dispatch; dedicated human escalation')
            if cat not in self.rules or b['asset'] not in self.sites.get(b['site'],()):raise Rejected('unresolved category or location')
            if link:
                c=self.db.execute('SELECT * FROM dispatch_cases WHERE id=?',(link,)).fetchone()
                if not c or (c['site'],c['asset'],c['category'])!=(b['site'],b['asset'],cat) or c['created']>now or not self._open(link) or (b['episode'] and c['episode'] and b['episode']!=c['episode']):raise Rejected('incompatible case')
                out=self._set(rid,'linked','review_confirmed',link)
            else:
                if b['episode'] and self.db.execute('SELECT 1 FROM dispatch_cases WHERE site=? AND asset=? AND category=? AND episode=?',(b['site'],b['asset'],cat,b['episode'])).fetchone():raise Rejected('existing episode requires separate correction')
                out=self._route(rid,b,cat,'dispatch_service',now)
            self._emit('review',rid,{**out,'actor':actor,'note_hash':digest(note),'at':now});return out
    def status(self,src,actor,rid):
        self.u._role(src,actor,{'coordinator','reviewer','director'})
        r=self.db.execute('SELECT * FROM dispatch_reports WHERE src=? AND id=?',(src,rid)).fetchone()
        if not r:raise Rejected('report scope')
        out=self._result(r)
        if r['case_id']:
            rows=self.db.execute('SELECT j.state FROM urban_jobs j JOIN dispatch_cases c ON c.incident=j.incident WHERE c.id=?',(r['case_id'],)).fetchall()
            states=[x[0] for x in rows];out['progress']='completed' if states and all(s=='closed' for s in states) else ('attention' if 'withdrawn' in states else 'in_progress')
        return out
    def queue(self,actor):
        self.u._role(self.center,actor,{'reviewer','coordinator'})
        return [dict(r) for r in self.db.execute("SELECT id,src,body,reason,category FROM dispatch_reports WHERE state='review' ORDER BY reason!='hazard_review',created,id")]
    def work_context(self,org,actor,job):
        d=self.u.detail(org,actor,job)
        c=self.db.execute('SELECT c.site,c.asset,c.category FROM dispatch_cases c JOIN urban_jobs j ON j.incident=c.incident WHERE j.id=?',(job,)).fetchone()
        if not c:raise Rejected('not a dispatch job')
        return {'category':c['category'],'site':c['site'] if d['site'] else None,'asset':c['asset'] if d['site'] else None}
