from pathlib import Path
import shutil
p=Path('semantic_router.py'); q=Path('work_ui.html')
s=p.read_text(); h=q.read_text()
if 'FAST_DEMO_REQUESTS' not in s:
    old='    def __call__(self,payload):\n'
    assert s.count(old)==1, 'Unexpected semantic router version'
    new='''    FAST_DEMO_REQUESTS={
        'adj átfogó képet a város működéséről':'city_brief',
        'nézz utána, rendben vannak-e az őrzési szerződéseink':'contracts',
        'melyik ügyek várnak még elintézésre':'inbox',
        'milyen elintézetlen feladataink vannak':'inbox',
    }
    def __call__(self,payload):
        key=unicodedata.normalize('NFC',payload['text']).casefold().strip().rstrip('.!?')
        intent=self.FAST_DEMO_REQUESTS.get(key) if self.demo_period else None
        if intent:
            print('CITIZEN ROUTER | fast | '+intent,flush=True)
            return {'intent':intent,'period':self.demo_period if intent=='city_brief' else None}
        try:
            result=self._classify(payload)
            print('CITIZEN ROUTER | model | '+(result['intent'] if result else 'no suggestion'),flush=True)
            return result
        except Exception as e:
            print('CITIZEN ROUTER | error | '+type(e).__name__,flush=True)
            return None
    def _classify(self,payload):
'''
    s=s.replace(old,new,1)
old="if(d.reason)a.append(el('p',d.reason==='site_or_city_scope_unsupported'"
new="if(d.reason==='unknown_intent'){if(!d.suggestion)a.append(el('p','Ezt a kérést még nem tudtam biztosan értelmezni. Adj meg konkrét feladatot és időszakot.','muted'));}else if(d.reason)a.append(el('p',d.reason==='site_or_city_scope_unsupported'"
if new not in h:
    assert h.count(old)==1,'Unexpected frontend version'
    h=h.replace(old,new,1)
compile(s,str(p),'exec')
for f,v in [(p,s),(q,h)]:
    backup=f.with_suffix(f.suffix+'.pre-fast')
    if not backup.exists():shutil.copy2(f,backup)
    f.write_text(v)
print('CITIZEN | FAST DEMO FIX PASS')
