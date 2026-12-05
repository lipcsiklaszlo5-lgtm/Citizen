"""Bounded outcome-to-capability reasoning. No inferred facts, scopes or action authority."""
import re
from analyst import month

# Outcome requirements, not additional execution engines.
RULES={
 'economy': ('analysis','contracts','inbox','strategy'),
 'cost_diagnosis': ('analysis',),
 'service_continuity': ('inbox','contracts'),
 'guard_coverage': ('analysis','contracts'),
}
PATTERNS={
 'economy': r'(?:derítsd ki,? )?hogyan lehetne (?:gazdaságosabban|olcsóbban|hatékonyabban) működtetni az intézményt(?: anélkül,? hogy romlana a szolgáltatások színvonala)?|(?:csökkentsd|mérsékeld) a működési költségeket a szolgáltatások színvonalának megőrzésével',
 'cost_diagnosis': r'(?:derítsd ki|vizsgáld meg),? (?:miért nőttek a kiadások|miért emelkedtek a működési költségek|mi okozhatja a költségnövekedést)',
 'service_continuity': r'(?:derítsd ki|vizsgáld meg),? (?:mi veszélyezteti a szolgáltatások folytonosságát|hol akadhat el a működés)',
 'guard_coverage': r'(?:derítsd ki|vizsgáld meg),? (?:van-e hiány a vagyonvédelmi lefedettségben|teljesült-e a vállalt őrzési idő)',
}
# Named sites are deliberately not interchangeable with organization totals.
SITE=re.compile(r'\b(?:sárkányfürdő\w*|sárkány wellness\b|sárkány apartman\b|kemping\w*|inkubátorház\w*|városi piac\w*|sporttelep\w*|látogatói központ\w*|nyírbátor\w*)')

def parse_outcome(t):
 if SITE.search(t):
  return {'intent':'clarify','period':None,'clarification':'site_or_city_scope_unsupported'}
 m=re.fullmatch(r'(\d{4}-\d{2}):\s*(.+)',t)
 if m:p,body=m.groups()
 else:
  m=re.fullmatch(r'(.+?)[ ,]+(\d{4}-\d{2})(?: időszakra)?',t)
  if not m:return None
  body,p=m.groups()
 body=body.rstrip('.!?')
 if body.startswith('kérlek, '):body=body[8:]
 matches=[g for g,pattern in PATTERNS.items() if re.fullmatch(pattern,body)]
 if len(matches)!=1:return None
 month(p)
 from task_plan import validate
 g=matches[0]
 return {'intent':'mission','period':p,'goals':validate(list(RULES[g])),'outcome':g}

def cost_bridge(cur,prev):
 """Arithmetic decomposition, not causal attribution."""
 keys=('operating_cost','energy_cost','maintenance_cost')
 if any(s.get('issues') or s.get('conflicts') or any(k not in s.get('facts',{}) for k in keys) for s in (cur,prev)):return None
 def split(s):
  a,b,c=(s['facts'][k]['value'] for k in keys);return (a,b,c,a-b-c)
 a,b=split(cur),split(prev)
 if min(a[3],b[3])<0:return None
 return {'total_delta_huf':a[0]-b[0],'components_huf':dict(zip(('energy','maintenance','other_residual'),(x-y for x,y in zip(a[1:],b[1:])))), 'basis':'arithmetic_only_unverified_imports','causal_attribution':False}

def brief(goal,data,status):
 """Evidence coverage, not an assertion of causality or future service quality."""
 report=data.get('report',{});cur=report.get('current',{});prev=report.get('previous',{})
 gaps=[]
 metrics={'economy':('operating_cost','energy_cost','maintenance_cost','operating_budget','receivables'), 'cost_diagnosis':('operating_cost','energy_cost','maintenance_cost'), 'guard_coverage':('security_required','security_verified'), 'service_continuity':()}[goal]
 for label,snap in [('current',cur),('previous',prev)]:
  for metric in metrics:
   if label=='previous' and metric in {'operating_budget','receivables','security_required','security_verified'}:continue
   if metric not in snap.get('facts',{}):gaps.append(label+':'+metric)
  if snap.get('issues') or snap.get('conflicts'):gaps.append(label+':data_quality')
 if goal in {'economy','guard_coverage','service_continuity'} and not data.get('contracts'):gaps.append('contract_records')
 if goal in {'economy','service_continuity'}:gaps.append('measured_service_quality')
 if goal=='economy' and 'dossier' not in data:gaps.append('validated_scenario')
 bridge=cost_bridge(cur,prev) if goal in {'economy','cost_diagnosis'} else None
 if goal in {'economy','cost_diagnosis'} and bridge is None:gaps.append('comparable_cost_breakdown')
 if goal=='cost_diagnosis':gaps.append('causal_evidence')
 if goal=='guard_coverage':gaps.append('independent_physical_presence')
 return {'objective':goal,'scope':'selected_organization_only','workflow_status':status,'evidence_gaps':gaps,'cost_bridge':bridge,'findings':report.get('findings',[]),'open_jobs':sum(j.get('state')!='closed' for j in data['jobs']) if 'jobs' in data else None,'contract_count':len(data['contracts']) if 'contracts' in data else None,'service_quality_proven':False,'causality_proven':False,'action_authorized':False}
