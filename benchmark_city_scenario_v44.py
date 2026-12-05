"""Deterministic CPU benchmark: synthetic monthly budgets, no external systems."""
import json,random,time
from test_urban import setup
from test_site_intelligence import raw,P
from site_intelligence import demo_sites
from work import Work
from city_scenario import report
from test_city_scenario import make,seed

def main():
 start=time.perf_counter();rng=random.Random(44);n=30;cases=0;gap_reduced=0;remaining=0;transfers=0;events=0
 for i in range(n):
  k,u=setup();w=Work(u,sites=demo_sites())
  for org,site in sorted(w.sites.sites):
   budget=rng.randint(10000,50000);cost=rng.randint(6000,55000)
   w.sites.ingest_many(org,'c',site,[(P,raw(site,v={'operating_budget':budget,'operating_cost':cost},org=org))],1)
  anchor=k.anchor();r=report(w,'d',P,2);assert r['coverage']=={'complete_sites':9,'configured_sites':9} and not r['action_authorized'] and k.anchor()==anchor and k.verify()
  for z in r['scenarios']:
   # Independent lower bound and conservation check from input and output sums.
   a=z['sites'];assert sum(x['uniform_budget_huf'] for x in a)==sum(x['pooled_budget_huf'] for x in a)
   assert sum(max(0,x['cost_huf']-x['pooled_budget_huf']) for x in a)==max(0,sum(x['cost_huf']-x['uniform_budget_huf'] for x in a))
   assert z['pooled_gap_huf']<=z['uniform_gap_huf'] and all(x['pooled_budget_huf']>=0 for x in a)
   cases+=1;gap_reduced+=z['pooled_gap_huf']<z['uniform_gap_huf'];remaining+=z['pooled_gap_huf']>0;transfers+=len(z['transfers'])
  events+=k.db.execute('SELECT count(*) FROM events').fetchone()[0];k.db.close()
 k,w=make();seed(w);r=report(w,'d',P,2);example=[{key:z[key] for key in ('cut_pct','total_budget_huf','historical_cost_huf','uniform_gap_huf','pooled_gap_huf','hypothetical_reallocation_huf')} for z in r['scenarios']];k.db.close()
 print(json.dumps({'benchmark':'CITY_SCENARIO_V44','seed':44,'synthetic_portfolios':n,'sites_per_portfolio':9,'scenarios_checked':cases,'scenarios_with_reduced_modeled_gap':gap_reduced,'scenarios_with_remaining_gap':remaining,'hypothetical_transfer_lines':transfers,'audited_input_events_including_setup':events,'all_ledgers_valid':True,'ledger_mutations_by_report':0,'actual_transfers':0,'llm_calls':0,'example_three_sites':example,'wall_seconds':round(time.perf_counter()-start,3)},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
