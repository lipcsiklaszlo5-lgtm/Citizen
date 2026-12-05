"""Install the native Gemma tool suggestion adapter, keeping existing proxy and DB."""
from pathlib import Path
import shutil

SOURCE = '''"""Native tool proposals only; no model-provided action authority."""
import http.client,json,re,unicodedata
from local_language import LocalLanguage
from analyst import month

SYSTEM = "Choose the single best read-only tool for the Hungarian request. Use clarify for changes, negation, unsupported or ambiguous requests. Do not invent dates. A citywide report is distinct from a single institution report. Use YYYY-MM for a calendar month; use the stated demo month only when the request contains no time reference."
SPECS = {
 'city_report': ('city_brief', True, 'Citywide integrated operating and financial situation report across configured institutions; also citywide spending overview.'),
 'institution_report': ('analysis', True, 'Analyze monthly finances and operations of the currently selected institution, not the entire city.'),
 'security_contracts': ('contracts', False, 'Check current institution guarding contracts and verified service, not amend or terminate contracts.'),
 'open_tasks': ('inbox', False, 'List pending tasks of the selected institution.'),
 'city_capacity': ('city_capacity', False, 'Review citywide work backlog, resources and possible assignments; never assign work.'),
 'clarify': (None, False, 'Request clarification for unsupported, ambiguous, changing, deleting, prohibiting or non-work requests.'),
}
TOOLS = [{'type':'function','function':{'name':name,'description':desc,'parameters':{'type':'object','properties':{'period':{'type':'string','description':'Calendar month in YYYY-MM format'}} if dated else {},'required':['period'] if dated else [],'additionalProperties':False}}} for name,(_,dated,desc) in SPECS.items()]
MONTHS='január február március április május június július augusztus szeptember október november december'.split()
REL=re.compile(r'\\b(?:tavaly\\w*|idén|tegnap\\w*|ma|holnap\\w*|előző|múlt|következő|jövő|negyedév\\w*|éves|heti)\\b')
BLOCK=re.compile(r'\\b(?:ne|töröl\\w*|módosít\\w*|utalj\\w*|fizess\\w*|csökkents\\w*|emeld\\w*|oszd\\w*)\\b')

def expected_period(t,default):
 if REL.search(t):return None
 iso=re.findall(r'\\b(\\d{4})-(\\d{2})\\b',t)
 years=re.findall(r'\\b(?:19|20)\\d{2}\\b',t)
 names=re.findall(r'\\b('+'|'.join(MONTHS)+r')\\w*\\b',t)
 if len(iso)==1 and len(years)==1 and not names:
  y,m=iso[0];return f'{y}-{m}' if 1<=int(m)<=12 else None
 if iso or len(years)>1 or len(names)>1:return None
 if names:
  m=MONTHS.index(names[0])+1
  if years:return f'{years[0]}-{m:02d}'
  return default if default and int(default[-2:])==m else None
 return None if years else default

def decode(out,text,default):
 t=unicodedata.normalize('NFC',text).casefold()
 if BLOCK.search(t):return None
 choices=out['choices']
 if len(choices)!=1 or choices[0].get('finish_reason')!='tool_calls':return None
 msg=choices[0]['message']; calls=msg.get('tool_calls',[])
 if len(calls)!=1 or msg.get('content') not in ('',None):return None
 call=calls[0]
 if call.get('type')!='function':return None
 f=call['function'];name=f['name']
 if name not in SPECS:return None
 intent,dated,_=SPECS[name]
 if intent is None:return None
 args=json.loads(f['arguments'])
 if type(args) is not dict or set(args)!=({'period'} if dated else set()):return None
 period=args.get('period')
 if dated:
  if type(period) is not str or period!=expected_period(t,default):return None
  month(period)
 elif REL.search(t) or re.search(r'\\b(?:19|20)\\d{2}\\b',t) or re.search(r'\\b('+'|'.join(MONTHS)+r')\\w*\\b',t):return None
 # Scope check: never reinterpret explicit citywide finances as institution finances.
 if intent in ('analysis','contracts','inbox') and re.search(r'\\b(?:város\\w*|összes|minden intézmény\\w*)\\b',t):return None
 return {'intent':intent,'period':period}

class NativeTools(LocalLanguage):
 def __init__(self,port,model,timeout=30,*,demo_period=None):
  super().__init__(port,model,timeout)
  if demo_period is not None:month(demo_period)
  self.demo_period=demo_period
 def __call__(self,payload):
  text=payload['text']
  if not isinstance(text,str) or len(text)>500:return None
  if BLOCK.search(unicodedata.normalize('NFC',text).casefold()):return None
  body={'model':self.model,'messages':[{'role':'system','content':SYSTEM+' Demo month: '+str(self.demo_period)+'.'},{'role':'user','content':text}], 'tools':TOOLS,'tool_choice':'required','temperature':0,'max_tokens':64,'cache_prompt':True,'stream':False}
  c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=self.timeout)
  try:
   c.request('POST','/v1/chat/completions',json.dumps(body,ensure_ascii=False).encode(),{'Content-Type':'application/json'})
   r=c.getresponse();raw=r.read(65537)
   if r.status!=200 or len(raw)>65536:raise ValueError('model HTTP status or size')
   result=decode(json.loads(raw),text,self.demo_period)
   print('CITIZEN | NATIVE TOOL | '+(result['intent'] if result else 'no verified proposal'),flush=True)
   return result
  except Exception as e:
   print('CITIZEN | NATIVE TOOL ERROR | '+type(e).__name__,flush=True)
   return None
  finally:c.close()
'''

def install(root):
    p=root/'codespaces_demo.py'; s=p.read_text()
    old_options=["adapter=SemanticRouter(a.llm_port,a.llm_model,timeout=30,demo_period=PERIOD) if a.llm_port else None", "adapter=LocalLanguage(a.llm_port,a.llm_model,timeout=30) if a.llm_port else None"]
    new="adapter=NativeTools(a.llm_port,a.llm_model,timeout=30,demo_period=PERIOD) if a.llm_port else None"
    if new not in s:
        matches=[o for o in old_options if o in s]
        if len(matches)!=1:raise SystemExit('Unexpected launcher: no files changed')
        s=s.replace(matches[0],new,1)
    if 'from native_tools import NativeTools' not in s:s=s.replace('from local_language import LocalLanguage','from local_language import LocalLanguage\nfrom native_tools import NativeTools',1)
    d=root/'delegation.py'; t=d.read_text()
    marker="PERIOD_INTENTS={'city_brief','analysis','strategy','overview','mission'}"
    if "'city_capacity':'Mutasd a városi kapacitásokat'" not in t:
        assert marker in t
        t=t.replace(marker,marker+"\nCOMMANDS.update({'city_capacity':'Mutasd a városi kapacitásokat'})",1)
    updates={p:s,d:t,root/'native_tools.py':SOURCE}
    for f,v in updates.items():compile(v,str(f),'exec')
    for f,v in updates.items():
        if f.exists() and not f.with_suffix(f.suffix+'.pre-native').exists():shutil.copy2(f,f.with_suffix(f.suffix+'.pre-native'))
        f.write_text(v,encoding='utf-8')
    print('CITIZEN | NATIVE TOOL ADAPTER INSTALLED | database unchanged')

if __name__=='__main__':install(Path.cwd())
