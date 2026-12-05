"""Small deterministic capability compiler. No arbitrary tool calls or code."""
import re,unicodedata
from analyst import month,require

GOALS={'analysis':'elemezd a kiadásokat','inbox':'mutasd a nyitott ügyeket','contracts':'ellenőrizd a vagyonvédelmi szerződéseket','strategy':'készíts intézkedési tervet'}
ALIASES={v:k for k,v in GOALS.items()}
ALIASES.update({'vizsgáld át a kiadásokat':'analysis','ellenőrizd a vagyonvédelmi teljesítéseket':'contracts','mutasd a feladatokat':'inbox','dolgozz ki intézkedési tervet':'strategy'})

def validate(goals):
 require(type(goals) is list and 1<=len(goals)<=4 and all(type(g) is str and g in GOALS for g in goals),'invalid task goals')
 require(len(set(goals))==len(goals),'duplicate task goals')
 return [g for g in GOALS if g in goals]

def render(goals,period):
 month(period);goals=validate(goals)
 return period+': '+' és '.join(GOALS[g] for g in goals)

def parse(text):
 t=unicodedata.normalize('NFC',text).strip().casefold().rstrip('.!?')
 m=re.fullmatch(r'(\d{4}-\d{2}):\s*(.+)',t)
 if m:p,body=m.groups()
 else:
  m=re.fullmatch(r'(.+?)[ ,]+(\d{4}-\d{2})(?: időszakra)?',t)
  if not m:return None
  body,p=m.groups()
 if body.startswith('kérlek, '):body=body[8:]
 parts=re.split(r'\s+és\s+|;\s*',body)
 if not all(s in ALIASES for s in parts):return None
 goals=[ALIASES[s] for s in parts]
 if len(set(goals))!=len(goals):return None
 month(p);return {'intent':'mission','period':p,'goals':validate(goals)}

def compile_steps(goals,files):
 goals=validate(goals);plan=[]
 if files:plan.append('stage_documents')
 if 'analysis' in goals or 'strategy' in goals or files:plan.append('analyze')
 if 'inbox' in goals:plan.append('read_scoped_inbox')
 if 'contracts' in goals or 'strategy' in goals:plan.append('reconcile_existing_snapshots')
 if 'strategy' in goals:plan.append('plan_and_check')
 return tuple(plan)
