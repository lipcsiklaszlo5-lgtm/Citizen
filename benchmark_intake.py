import json,time,sys
from pathlib import Path
from collections import Counter
from intake import intake

def run(root):
 report=[]
 for batch in sorted(Path(root).iterdir()):
  start=time.perf_counter(); result=intake(batch/'input'); elapsed=time.perf_counter()-start
  truth=json.loads((batch/'oracle.json').read_text()); actual=result['cases']; expected=truth['cases']; matched=sum(k in actual and actual[k]['status']==v['status'] and actual[k]['duplicates']==v['duplicates'] for k,v in expected.items())
  row=dict(batch=batch.name,files=result['files'],expected_records=truth['records'],actual_records=result['records'],expected_cases=len(expected),actual_cases=len(actual),correct=matched,expected_status=dict(Counter(v['status'] for v in expected.values())),status=dict(Counter(v['status'] for v in actual.values())),duplicates=sum(v['duplicates'] for v in actual.values()),expected_duplicates=sum(v['duplicates'] for v in expected.values()),unsafe_clear=sum(v['status']!='consistent' and actual.get(k,{}).get('status')=='consistent' for k,v in expected.items()),issues=result['issues'],candidates=result['draft_candidates'],seconds=elapsed)
  report.append(row); (batch/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)); print(json.dumps(row,ensure_ascii=False))
 return report
if __name__=='__main__':
 report=run(sys.argv[1]); Path('benchmark_intake.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
