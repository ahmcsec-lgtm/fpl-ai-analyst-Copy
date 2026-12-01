"""Synthetic CPU benchmark; not evidence of FPL predictive skill."""
from datetime import datetime,timedelta,timezone
from random import Random
from time import perf_counter
from adaptive_v88 import evaluate, SPECS

rng=Random(88); start=datetime(2025,8,15,tzinfo=timezone.utc)
for key in SPECS:
    rows=[]
    for gw in range(1,25):
        t=start+timedelta(days=7*(gw-1)); n=500 if key in ('xp','minutes') else 1
        for i in range(n):
            if key=='xp': b=rng.uniform(0,8); alt=rng.uniform(0,8); target=.6*b+.4*alt+rng.uniform(-2,2)
            elif key=='minutes': b=rng.uniform(0,90); alt=rng.uniform(0,90); target=.7*b+.3*alt
            elif key=='risk': b=rng.uniform(.1,.9); alt=0.; target=int(rng.random()<min(1,b+.1))
            else: b=rng.uniform(-1,4); alt=1; target=b-1+rng.uniform(-3,3)
            rows.append(dict(season='2025-26',gw=gw,id=str(i),cutoff=t.isoformat(),resolved=(t+timedelta(days=2 if n==500 else 16)).isoformat(),base=b,alternative=alt,target=target))
    t=perf_counter(); result=evaluate(key,rows,start+timedelta(days=200)); elapsed=perf_counter()-t
    print(f'{key}: {elapsed:.3f}s | rows={result["rows"]} | GWs={result["gws"]} | eligible walk-forward GWs={result["validation_gws"]} | validation_pass={result["validation_pass"]}')
