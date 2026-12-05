"""Reproducible synthetic experiment; run with python benchmark.py (pytest installed)."""
import json,time,statistics
from test_learning import fixture,proposal

def run():
    start=time.perf_counter(); result={}
    for regime in ['stable','early','drift']:
        reports=[proposal(fixture(regime,seed=s)) for s in range(100,110)]
        result[regime]={'runs':len(reports),'review':sum(r['status']=='review' for r in reports),'abstain':sum(r['status']=='abstain' for r in reports),'holdout_episodes':sum(r['holdout_n'] for r in reports),'baseline_fp':sum(r['holdout_baseline']['fp'] for r in reports),'candidate_fp':sum(r['holdout_candidate']['fp'] for r in reports),'baseline_tp':sum(r['holdout_baseline']['tp'] for r in reports),'candidate_tp':sum(r['holdout_candidate']['tp'] for r in reports),'candidate_fn':sum(r['holdout_candidate']['fn'] for r in reports),'mean_candidate_lead_seconds':statistics.mean(r['holdout_candidate']['lead_seconds'] for r in reports),'baseline_lead_seconds':150,'thresholds':[r['threshold'] for r in reports]}
    result['example_seed42']={r:proposal(fixture(r)) for r in ['stable','early','drift']}
    result['wall_seconds']=time.perf_counter()-start
    return result
if __name__=='__main__':
    result=run()
    with open('benchmark.json','w') as f: json.dump(result,f,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='example_seed42'},indent=2))
