import json,sys,time
from pathlib import Path
from collections import Counter
from discovery import run,FIELDS

def evaluate(root):
 truth=json.loads((root/'oracle.json').read_text()); start=time.perf_counter(); result=run(root/'input'); elapsed=time.perf_counter()-start
 expected=truth['records']; actual={r['source']:r for r in result['records']}; correct_fields=sum(actual.get(s,{}).get(f)==e['fields'][f] for s,e in expected.items() for f in FIELDS)
 case_correct=0; wrong_links=0; links=0; wrong_clean=0; true_links=0; eligible_links=0; statuses=Counter(); errors=[]
 for c in result['cases']:
  aid=expected.get(c['anchor'],{}).get('case'); target=truth['cases'].get(aid,{}).get('status');statuses[c['status']]+=1
  case_correct+=c['status']==target
  if c['status']!=target:errors.append({'anchor':c['anchor'],'expected':target,'actual':c['status']})
  for r in c['records']:
   if r['source']==c['anchor']:continue
   links+=1; match=expected.get(r['source'],{}).get('case')==aid;wrong_links+=not match
   if target!='ambiguous':true_links+=match
  if c['status']=='consistent' and target!='consistent':wrong_clean+=1
 for c in truth['cases'].values():
  if c['status']!='ambiguous':eligible_links+=len(c['roles'])-1
 summary=dict(files=len(truth['formats']),expected_records=len(expected),extracted=len(actual),unexpected_records=len(actual.keys()-expected.keys()),correct_fields=correct_fields,total_fields=len(expected)*len(FIELDS),cases_correct=case_correct,cases_total=len(truth['cases']),links=links,wrong_links=wrong_links,eligible_links=eligible_links,eligible_links_found=true_links,wrong_consistent=wrong_clean,statuses=dict(statuses),unlinked=len(result['unlinked']),issue_reasons=dict(Counter(x['reason'] for x in result['issues'])),errors=errors,seconds=round(elapsed,3))
 (root/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));return summary
if __name__=='__main__':
 root=Path(sys.argv[1]);res={p.name:evaluate(p) for p in sorted(root.iterdir()) if p.is_dir()};print(json.dumps(res,ensure_ascii=False,indent=2));Path('benchmark_discovery.json').write_text(json.dumps(res,ensure_ascii=False,indent=2))
