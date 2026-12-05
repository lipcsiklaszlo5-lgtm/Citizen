"""Bounded Hungarian delegation, optional untrusted language adapter. No tool authority."""
import re, unicodedata
from analyst import month, prior
from citizen import Rejected

MONTHS='január február március április május június július augusztus szeptember október november december'.split()
COMMANDS={'city_brief':'Készíts városvezetői döntési jelentést {period}','mission':'Készíts teljes működési jelentést és intézkedési tervet {period}','analysis':'Elemezd {period} havi működését','strategy':'Készíts intézkedési tervet {period}', 'overview':'Készíts működési áttekintést {period}', 'inbox':'Mutasd a feladatokat','contracts':'Ellenőrizd a vagyonvédelmi szerződéseket'}
PERIOD_INTENTS={'city_brief','analysis','strategy','overview','mission'}
COMMANDS.update({'city_capacity':'Mutasd a városi kapacitásokat'})

def command(intent,period):
 if intent not in COMMANDS:raise Rejected('unknown intent')
 if intent in PERIOD_INTENTS:month(period)
 elif period is not None:raise Rejected('unexpected period')
 return COMMANDS[intent].format(period=period)

def resolve(text,context,base):
 t=unicodedata.normalize('NFC',text).strip().casefold().rstrip('.!?')
 # Only whole utterance patterns. No keyword-triggered actions.
 p=base(text)
 if p['intent']!='clarify':return p,'explicit'
 t=re.sub(r'\b(\d{4})[. ]+('+'|'.join(MONTHS)+r')\b',lambda m:f'{m[1]}-{MONTHS.index(m[2])+1:02d}',t)
 patterns={
 'mission':r'(?:kérlek,? )?készíts (?:egy )?teljes működési jelentést és intézkedési tervet (?:a )?(\d{4}-\d{2})(?: időszakra)?',
 'analysis':r'(?:kérlek,? )?(?:elemezd|nézd át|vizsgáld át) (?:a )?(\d{4}-\d{2})(?: havi)? (?:működést|adatokat|kiadásokat)',
 'strategy':r'(?:kérlek,? )?(?:készíts|dolgozz ki) (?:egy )?(?:intézkedési tervet|költségcsökkentési tervet) (?:a )?(\d{4}-\d{2})(?: időszakra)?',
 'overview':r'(?:készíts|adj) (?:egy )?(?:teljes |havi )?(?:működési áttekintést|helyzetképet) (?:a )?(\d{4}-\d{2})(?: időszakról)?',
 }
 for kind,pattern in patterns.items():
  m=re.fullmatch(pattern,t)
  if m:month(m[1]);return {'intent':kind,'period':m[1]},'explicit'
 from outcome import parse_outcome
 outcome=parse_outcome(t)
 if outcome:return outcome,'outcome' if outcome['intent']=='mission' else 'scope_clarification'
 from task_plan import parse
 composed=parse(t)
 if composed:return composed,'composed'
 aliases={'milyen feladatok vannak nyitva':'inbox','ellenőrizd a vagyonvédelmi teljesítéseket':'contracts','mutasd a szerződéseket':'contracts'}
 if t in aliases:return {'intent':aliases[t],'period':None},'explicit'
 if context:
  old=context.get('period');kind=context.get('intent')
  if old and kind in PERIOD_INTENTS:
   carried={k:context[k] for k in ('goals','outcome') if k in context}
   m=re.fullmatch(r'(?:és |most )?(?:a )?(\d{4}-\d{2})(?:-t| hónapot| havi adatokat)?(?: is)?',t)
   if m:month(m[1]);return {'intent':kind,'period':m[1],**carried},'context'
   if t in {'és az előző hónapot','az előző hónapot is','most az előző hónapot'}:
    p=prior(old);month(p);return {'intent':kind,'period':p,**carried},'context'
   if kind=='city_brief':return {'intent':'clarify','period':None,'clarification':'city_followup_requires_explicit_scope'},'scope_clarification'
   if t in {'készíts erre intézkedési tervet','akkor készíts intézkedési tervet','készíts intézkedési tervet ehhez'}:return {'intent':'strategy','period':old},'context'
   if t in {'adj teljes áttekintést','készíts teljes áttekintést','mutasd a teljes képet'}:return {'intent':'overview','period':old},'context'
   if t in {'elemezd újra','frissítsd az elemzést'}:return {'intent':'analysis','period':old},'context'
 return {'intent':'clarify','period':None},'unresolved'

def suggest(adapter,text,context):
 """Only a candidate for explicit resubmission. Never executes, even if valid."""
 if adapter is None:return None
 try:
  raw=adapter({'text':text,'context':context,'allowed_intents':sorted(COMMANDS)})
  if type(raw) is not dict:return None
  if set(raw)=={'intent','period','goals'} and raw['intent']=='mission':
   from task_plan import render
   return render(raw['goals'],raw['period'])
  if set(raw)!={'intent','period'} or type(raw['intent']) is not str:return None
  return command(raw['intent'],raw['period'])
 except Exception:return None
