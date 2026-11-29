"""Synthetic capture + scoring benchmark. Does not measure FPL prediction accuracy."""
from time import perf_counter
from random import Random
from run_decisions_v87 import frozen_inputs, run_case
from decision_archive_v87 import new_record, evaluate_record, summarise


def main():
    rng=Random(87); weeks=[11,12,13]; players=[]
    positions=[1]*2+[2]*5+[3]*5+[4]*3
    for i in range(1,301):
        players.append(dict(id=i,element_type=positions[i-1] if i<=15 else i%4+1,team=(i-1)%20+1,now_cost=50 if i<=15 else rng.randint(40,90),status='a',web_name=f'P{i}',form='4.0'))
    xp={(p['id'],g):rng.uniform(1,8) for p in players for g in weeks}; mins={k:80. for k in xp}; ap={k:.94 for k in xp}; avail={k:1. for k in xp}
    fixtures={(g,c):[{}] for g in weeks for c in range(1,21)}; prior={p['id']:rng.uniform(1,6) for p in players}
    inp=frozen_inputs(players,weeks,xp,mins,ap,avail,fixtures,prior)
    start=perf_counter(); case=run_case(inp); record=new_record('live','2026-27',11,'2026-11-01T00:00:00Z','2026-11-02T00:00:00Z',inp,case,generated='2026-11-01T01:00:00Z',engine={'synthetic':True})
    capture=perf_counter()-start
    actual={g:dict(gw=g,deadline_utc=f'2026-11-{2+7*i:02d}T00:00:00Z',observed_utc=f'2026-11-{4+7*i:02d}T00:00:00Z',elements=[dict(id=p['id'],stats=dict(minutes=90,total_points=rng.randrange(-1,10))) for p in players]) for i,g in enumerate(weeks)}
    start=perf_counter(); results=[evaluate_record(record,actual) for _ in range(10)]; summary=summarise(results); elapsed=perf_counter()-start
    print(f'V8.7 synthetic capture: {capture:.3f}s; players={len(players)}; horizon={len(weeks)}; strategies={len(case["strategies"])}; frozen_paths={len(case["paths"])}; risk_pairs={len(case["risk_pairs"])}; samples=10000 per active pair; solver=Fast Greedy, beam=4, candidate_count=5, max_transfers=2, MILP seeds off')
    print(f'V8.7 scoring: {elapsed:.3f}s for 10 repeated evaluations of the same synthetic record (not independent experiments); evaluated={summary["evaluated"]}; chip_error={case["chip_error"]}')
if __name__=='__main__': main()
