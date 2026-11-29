"""V8.7 frozen decision research. No authenticated account or live-engine mutations.

One independent reference-squad experiment per GW, not a season-long manager.
Live frozen-input capture and retrospective frozen-forecast replay are never pooled.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
import argparse
import hashlib
import json
import math
import os
import subprocess
import tempfile
from statistics import mean

from learning_foundation import (DATA as V8_DATA, actual_map, archive, baseline,
    get, now, prior_rows, read, season_of, session, stamp)

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data' / 'learning_v87'
SCHEMA = 1
QUOTAS = {1: 2, 2: 5, 3: 5, 4: 3}
CHIPS = ('Wildcard', 'Free Hit', 'Bench Boost', 'Triple Captain')
ENGINE_FILES = ('fpl_engine.py','decision_v83.py','decision_v85.py','monte_carlo_v84.py',
                'run_decisions_v87.py','chip_strategy_v86.py','fast_greedy_v821.py','milp_v82.py','decision_archive_v87.py')
STRATEGIES = {'no_transfers':'No transfers', 'xp_only':'Net-xP-only (same beam)',
              'no_risk_ablation':'No Monte Carlo/timing (same beam)',
              'no_timing_ablation':'Monte Carlo, no timing penalty (same beam)',
              'auto':'V8.5 Auto AI', 'safe':'V8.5 Safe', 'balanced':'V8.5 Balanced',
              'aggressive':'V8.5 Aggressive', 'chip_baseline':'V8.6 ordinary baseline',
              'chip_policy':'V8.6 chip recommendation', 'captain_xp':'Highest-xP captain (Auto squad)'}


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
        allow_nan=False, separators=(',', ':')).encode()).hexdigest()


def atomic_json(path, obj, *, once=False):
    """Exclusive publication for immutable decisions. A failed write leaves no partial JSON."""
    path=Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, name=tempfile.mkstemp(prefix='.v87-', suffix='.tmp',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(obj,f,ensure_ascii=False,allow_nan=False,separators=(',',':')); f.write('\n')
            f.flush(); os.fsync(f.fileno())
        if once:
            try: os.link(name,path)  # atomic create, never overwrites an existing archive
            except FileExistsError: return False
        else: os.replace(name,path)
        return True
    finally:
        Path(name).unlink(missing_ok=True)


def provenance():
    try:
        commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True,stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError): commit='unknown'
    return {'commit':commit, 'files':{n:hashlib.sha256((ROOT/n).read_bytes().replace(b'\r\n',b'\n')).hexdigest() for n in ENGINE_FILES}}


def validate_record(doc):
    if doc.get('schema')!=SCHEMA or doc.get('mode') not in ('live','replay'):
        raise ValueError('Unknown decision archive schema/mode')
    start=stamp(doc['input_cutoff_utc']); end=stamp(doc['generated_utc']); deadline=stamp(doc['deadline_utc'])
    if not start<deadline or end<start or (doc['mode']=='live' and end>=deadline):
        raise ValueError('Not a pre-deadline decision')
    if digest(doc['input'])!=doc['input_sha256']:
        raise ValueError('Input hash mismatch')
    if digest(doc['case'])!=doc['case_sha256']:
        raise ValueError('Decision hash mismatch')
    g=int(doc['gw']); case=doc['case']; horizon=case['weeks']
    if not 1<=g<=38 or not 1<=len(horizon)<=6 or horizon!=list(range(g,g+len(horizon))) or horizon[-1]>38:
        raise ValueError('Invalid horizon')
    if doc['mode']=='replay' and len(horizon)!=1: raise ValueError('Historical forecast supports only one GW')
    if doc['input']['weeks']!=horizon: raise ValueError('Input horizon mismatch')
    if case['action'] not in ('ROLL','TRANSFER'): raise ValueError('Unknown action')
    if case['chip_action'] not in (None,'SAVE','UNAVAILABLE',*CHIPS): raise ValueError('Unknown chip action')
    if not {'auto','no_transfers','best_roll'}.issubset(case['paths']): raise ValueError('Missing matched baseline')
    for key, path in case['paths'].items():
        gs=[w['gw'] for w in path]
        if not gs or gs!=sorted(set(gs)) or any(x not in horizon for x in gs): raise ValueError('Invalid path '+key)
        for row in path: validate_line(row,case['positions'],case['clubs'])
    for key in case['strategies']:
        if key not in case['paths'] or [w['gw'] for w in case['paths'][key]]!=horizon:
            raise ValueError('Strategy horizon mismatch')
    validate_transfer_paths(doc['input'],case)
    for pair in case['risk_pairs']:
        a,b=(case['paths'][pair[k]] for k in ('candidate','reference'))
        if [r['gw'] for r in a]!=[r['gw'] for r in b]: raise ValueError('Unmatched risk horizon')
        r=pair['risk']
        if not all(math.isfinite(float(r[k])) for k in ('win_probability','loss_probability','tie_probability','p10_gain','p90_gain','simulated_gain')): raise ValueError('Invalid simulation')
        if any(not 0<=r[k]<=1 for k in ('win_probability','loss_probability','tie_probability')) or abs(sum(r[k] for k in ('win_probability','loss_probability','tie_probability'))-1)>1e-5 or r['p10_gain']>r['p90_gain']:
            raise ValueError('Invalid probability')
    return doc



def validate_transfer_paths(inputs,case):
    """Validate ordinary paths independently of the planner's ranking code."""
    market={int(p['id']):p for p in inputs['players']}; cfg=inputs['config']
    initial=set(case['initial_squad']); cash0=int(case['initial_bank']); ft0=int(case['initial_ft'])
    if len(initial)!=15 or cash0<0 or ft0!=cfg['ft'] or cash0+sum(int(market[i]['now_cost']) for i in initial)!=cfg['budget']:
        raise ValueError('Invalid reference budget or FT')
    # Chip policy has separate restoration/rebuild semantics and is validated
    # for formation, club caps, chip hit restrictions, and matched horizons.
    for key,path in case['paths'].items():
        if key.startswith('chip_'): continue
        if [w['gw'] for w in path]!=case['weeks']: raise ValueError('Incomplete ordinary path')
        held=set(initial); cash=cash0; ft=ft0
        for w in path:
            moves=w['moves']; out=[int(m['out']) for m in moves]; inc=[int(m['in']) for m in moves]
            if (len(set(out))!=len(out) or len(set(inc))!=len(inc) or not set(out)<=held or set(inc)&held
                or len(moves)>cfg['max_transfers'] or w.get('chip') is not None): raise ValueError('Illegal ordinary transfers')
            cash+=sum(int(market[i]['now_cost']) for i in out)-sum(int(market[i]['now_cost']) for i in inc)
            hit=4*max(0,len(moves)-ft)
            if cash<0 or w['hits']!=hit or (hit and not cfg['allow_hits']): raise ValueError('Invalid transfer cost or hit')
            held=held-set(out)|set(inc); ft=min(5,max(0,ft-len(moves))+1)
            if held!=set(w['xi']+w['bench']): raise ValueError('Transfer path does not match frozen squad')
    if bool(case['paths']['auto'][0]['moves'])!=(case['action']=='TRANSFER'): raise ValueError('Action mismatch')
    if case['paths']['best_roll'][0]['moves'] or any(w['moves'] for w in case['paths']['no_transfers']): raise ValueError('Invalid roll or no-transfer baseline')

def new_record(mode, season, gw, cutoff, deadline, inputs, case, *, generated=None, source=None, engine=None):
    doc=dict(schema=SCHEMA, mode=mode, season=season, gw=int(gw), input_cutoff_utc=cutoff,
             deadline_utc=deadline,generated_utc=generated or now().isoformat(),input=inputs,
             input_sha256=digest(inputs),case=case,case_sha256=digest(case),
             source=source or {},engine=engine or provenance())
    return validate_record(doc)


def valid_formation(counts):
    return counts[1]==1 and 3<=counts[2]<=5 and 2<=counts[3]<=5 and 1<=counts[4]<=3 and sum(counts.values())==11


def validate_line(row, positions, clubs=None):
    xi=list(row['xi']); bench=list(row['bench']); ids=xi+bench
    if len(xi)!=11 or len(bench)!=4 or len(set(ids))!=15: raise ValueError('Invalid frozen squad')
    pos=lambda p:int(positions[str(p)])
    if Counter(map(pos,ids))!=QUOTAS or not valid_formation(Counter(map(pos,xi))): raise ValueError('Invalid frozen formation')
    if clubs is not None and max(Counter(clubs[str(p)] for p in ids).values())>3: raise ValueError('Club cap')
    if row['captain'] not in xi or row['vice'] not in xi or row['captain']==row['vice']: raise ValueError('Invalid C/VC')
    if type(row['hits']) is not int or row['hits']<0 or row['hits']%4: raise ValueError('Invalid hits')
    if row.get('chip') not in (None,*CHIPS): raise ValueError('Unknown chip')
    if row.get('chip') in ('Wildcard','Free Hit') and row['hits']!=0: raise ValueError('Chip cannot incur hits')


def appeared(stats):
    # FPL substitution eligibility also includes an appearance via a card.
    return bool(stats.get('minutes',0)>0 or stats.get('yellow_cards',0)>0 or stats.get('red_cards',0)>0 or stats.get('played') is True)


def score_week(row, stats, positions):
    """Score a frozen XI using final player-GW totals; respect ordered legal subs.

    Missing records are not zero points. For multiple absences choose a maximum
    legal subset in bench order. Card-only appearance counts for substitutions;
    captain multiplier uses minutes (official captain no-minutes rule).
    """
    validate_line(row,positions)
    xi=list(row['xi']); bench=list(row['bench']); ids=xi+bench
    if any(p not in stats or 'total_points' not in stats[p] or 'minutes' not in stats[p] for p in ids):
        raise KeyError('Missing final player outcome')
    pts={p:float(stats[p]['total_points']) for p in ids}
    if not all(math.isfinite(x) for x in pts.values()): raise ValueError('Non-finite outcome')
    pos=lambda p:int(positions[str(p)])
    playing={p:appeared(stats[p]) for p in ids}
    gk=next(p for p in xi if pos(p)==1); bg=next(p for p in bench if pos(p)==1)
    missing=[p for p in xi if pos(p)!=1 and not playing[p]]
    reserves=[p for p in bench if pos(p)!=1 and playing[p]]
    used=[]
    # Search small subsets (at most 3 bench outfield players). Highest possible
    # number of legal substitutions; tie-break by original bench priority.
    for n in range(min(len(reserves),len(missing)),0,-1):
        found=False
        for sub in combinations(reserves,n):
            for out in combinations(missing,n):
                formation=Counter(map(pos,[p for p in xi if p not in out]+list(sub)))
                if valid_formation(formation): used=list(sub); found=True; break
            if found: break
        if found: break
    if not playing[gk] and playing[bg]: used.append(bg)
    effective=row['captain'] if stats[row['captain']]['minutes']>0 else (row['vice'] if stats[row['vice']]['minutes']>0 else None)
    captain_pts=pts[effective] if effective is not None else 0.
    normal=sum(pts[p] for p in xi)+sum(pts[p] for p in used)
    # Non-appearing players must have zero returns; card-only stays in XI.
    if any(not playing[p] and pts[p]!=0 for p in ids):
        raise ValueError("Points without an appearance or card")
    # Score is based on actual FPL total_points rather than recreating bonus rules.
    chip=row.get('chip')
    gross=(sum(pts.values()) if chip=='Bench Boost' else normal)+captain_pts*(2 if chip=='Triple Captain' else 1)
    best_c=max([pts[p] for p in xi if stats[p]['minutes']>0],default=0.)
    return dict(net=gross-row['hits'],gross=gross,hits=row['hits'],captain_bonus=captain_pts,
                captain_regret=max(0.,best_c-captain_pts),autosubs=used,chip=chip)


def actual_docs(folder):
    """Read V8 outcomes collected only after official finished + data_checked."""
    out={}
    for doc in archive(Path(folder),'actuals'):
        g=int(doc['gw'])
        if g in out or not 1<=g<=38 or stamp(doc['observed_utc'])<=stamp(doc['deadline_utc']):
            raise ValueError('Invalid finalized outcome archive')
        ids=[int(x['id']) for x in doc['elements']]
        if not ids or len(ids)!=len(set(ids)): raise ValueError('Invalid player outcome IDs')
        out[g]=doc
    return out


def evaluate_path(path, actuals, positions, cutoff):
    if any(w['gw'] not in actuals for w in path): return None
    rows=[]; observed=[]
    for w in path:
        doc=actuals[w['gw']]
        if cutoff>=stamp(doc['deadline_utc']) or stamp(doc['observed_utc'])<=stamp(doc['deadline_utc']):
            raise ValueError('Outcome timestamp violates decision cutoff')
        try: rows.append(dict(gw=w['gw'],**score_week(w,actual_map(doc),positions)))
        except KeyError: return None
        observed.append(stamp(doc['observed_utc']))
    return dict(net=sum(r['net'] for r in rows), gross=sum(r['gross'] for r in rows),
                hits=sum(r['hits'] for r in rows), captain_regret=sum(r['captain_regret'] for r in rows),
                resolved_utc=max(observed).isoformat(),weeks=rows)


def evaluate_record(doc, actuals):
    validate_record(doc); case=doc['case']; cutoff=stamp(doc['input_cutoff_utc'])
    # Also reject a live decision whose computation actually crossed a subsequently corrected deadline.
    if doc['mode']=='live': cutoff=stamp(doc['generated_utc'])
    paths={k:evaluate_path(v,actuals,case['positions'],cutoff) for k,v in case['paths'].items()}
    auto=paths['auto']; roll=paths.get('best_roll'); transfer=paths.get('best_transfer'); no=paths['no_transfers']
    result=dict(gw=doc['gw'],mode=doc['mode'],cutoff=doc['input_cutoff_utc'],generated=doc['generated_utc'],
                horizon=case['weeks'],action=case['action'],chip_action=case.get('chip_action'),paths=paths,
                strategies=case['strategies'],risk=[],transfer=None,hit=None,regret=None,captain=None,chip=None)
    if auto and no:
        options=[paths[k]['net'] for k in ('ROLL','ONE','TWO','THREE') if paths.get(k)]
        # Only evaluate regret once ALL frozen first-action alternatives have outcomes.
        if all(paths[k] is not None for k in ('ROLL','ONE','TWO','THREE') if k in paths) and options:
            result['regret']=max(0.,max(options)-auto['net'])
        result['captain']={'bonus':sum(w['captain_bonus'] for w in auto['weeks']), 'regret':auto['captain_regret'], 'weeks':len(auto['weeks'])}
        if roll and transfer:
            delta=transfer['net']-roll['net']; chosen=case['action']
            result['transfer']=dict(delta=delta,chosen=chosen,correct=(delta>=0 if chosen=='TRANSFER' else delta<=0),chosen_gain=auto['net']-(roll['net'] if chosen=='TRANSFER' else transfer['net']),tie=delta==0)
        # Highest PROJECTED net-xP no-hit path, fixed before outcomes (not hindsight).
        ref_key=case.get('no_hit_reference','no_transfers'); ref=paths.get(ref_key)
        if auto['hits']>0 and ref:
            result['hit']=dict(cost=auto['hits'],gross_gain=auto['gross']-ref['gross'],net_gain=auto['net']-ref['net'],reference=ref_key)
    if paths.get('chip_policy') and paths.get('chip_baseline'):
        result['chip']=dict(action=case.get('chip_action'),net_gain=paths['chip_policy']['net']-paths['chip_baseline']['net'])
    seen=set()
    for pair in case['risk_pairs']:
        a,b=paths[pair['candidate']],paths[pair['reference']]
        if not a or not b: continue
        signature=(pair['family'],digest(case['paths'][pair['candidate']]),digest(case['paths'][pair['reference']]))
        if signature in seen: continue
        seen.add(signature); r=pair['risk']; delta=a['net']-b['net']
        result['risk'].append(dict(family=pair['family'],candidate=pair['candidate'],reference=pair['reference'],
            p=float(r['win_probability']),win=int(delta>0),delta=delta,predicted_gain=float(r['simulated_gain']),
            covered=int(r['p10_gain']<=delta<=r['p90_gain']),resolved_utc=max(stamp(a['resolved_utc']),stamp(b['resolved_utc'])).isoformat(),
            horizon_weeks=len(case['paths'][pair['candidate']]),start_gw=case['paths'][pair['candidate']][0]['gw'],
            input_cutoff_utc=doc['input_cutoff_utc'],generated_utc=doc['generated_utc'],mode=doc['mode'],gw=doc['gw']))
    return result


def reliability_bin(p): return min(4,int(p*5))


def calibration(rows, *, min_prior=10):
    """Walk-forward diagnostic only: fit bin frequency on already resolved pairs.

    Overlapping horizons are correlated observations, not independent trials.
    Replay uses source capture time; live also requires prior generated time.
    """
    result=[]
    for family in sorted({r['family'] for r in rows}):
        group=[r for r in rows if r['family']==family]; bins=[]; wf=[]
        for i in range(5):
            b=[r for r in group if reliability_bin(r['p'])==i]
            if b: bins.append(dict(bin=f'{i*20}–{(i+1)*20}%',n=len(b),mean_pred=mean(r['p'] for r in b),win_rate=mean(r['win'] for r in b)))
        for r in sorted(group,key=lambda q:stamp(q['input_cutoff_utc'])):
            cutoff=stamp(r['input_cutoff_utc'])
            prior=[q for q in group if q['mode']==r['mode'] and stamp(q['input_cutoff_utc'])<cutoff
                   and stamp(q['resolved_utc'])<=cutoff and (q['mode']=='replay' or stamp(q['generated_utc'])<=cutoff)
                   and reliability_bin(q['p'])==reliability_bin(r['p'])]
            if len(prior)>=min_prior:
                calibrated=(sum(q['win'] for q in prior)+2*r['p'])/(len(prior)+2)
                wf.append(((r['p']-r['win'])**2,(calibrated-r['win'])**2))
        result.append(dict(family=family,n=len(group),raw_brier=mean((r['p']-r['win'])**2 for r in group),
            interval_coverage=mean(r['covered'] for r in group),gain_bias=mean(r['predicted_gain']-r['delta'] for r in group),
            bins=bins,walk_forward_n=len(wf),walk_forward_raw_brier=mean(x[0] for x in wf) if wf else None,
            walk_forward_calibrated_brier=mean(x[1] for x in wf) if wf else None))
    return result


def summarise(records):
    complete=[r for r in records if r['paths']['auto'] is not None and r['paths']['no_transfers'] is not None]
    transfers=[r['transfer'] for r in complete if r['transfer']]; hits=[r['hit'] for r in complete if r['hit']]; chips=[r['chip'] for r in complete if r['chip']]
    regrets=[r['regret'] for r in complete if r['regret'] is not None]; capt=[r['captain'] for r in complete if r['captain']]
    strategies=[]
    for key,label in STRATEGIES.items():
        ref='chip_baseline' if key=='chip_policy' else 'auto' if key=='captain_xp' else 'no_transfers'
        paired=[(r['paths'][key],r['paths'][ref]) for r in complete if key in r['strategies'] and r['paths'].get(key) and r['paths'].get(ref)]
        if paired: strategies.append(dict(strategy=label,reference=STRATEGIES[ref],n=len(paired),avg_net=mean(a['net'] for a,b in paired),avg_gain=mean(a['net']-b['net'] for a,b in paired),win_rate=mean(a['net']>b['net'] for a,b in paired)))
    chip_pairs=[p for r in records for p in r['risk'] if p['family'] in CHIPS]
    return dict(captured=len(records),evaluated=len(complete),pending=len(records)-len(complete),
        chip_counterfactuals=[dict(chip=k,horizon_weeks=h,n=len(b),avg_gain=mean(x['delta'] for x in b),win_rate=mean(x['win'] for x in b)) for k,h in sorted({(p['family'],p['horizon_weeks']) for p in chip_pairs}) if (b:=[x for x in chip_pairs if x['family']==k and x['horizon_weeks']==h])],
        average_gain=mean(r['paths']['auto']['net']-r['paths']['no_transfers']['net'] for r in complete) if complete else None,
        average_regret=mean(regrets) if regrets else None,regret_n=len(regrets),
        transfer=dict(n=len(transfers),correct_rate=mean(t['correct'] for t in transfers) if transfers else None,
            tie_n=sum(t['tie'] for t in transfers),average_chosen_gain=mean(t['chosen_gain'] for t in transfers) if transfers else None,
            roll_n=sum(t['chosen']=='ROLL' for t in transfers),transfer_n=sum(t['chosen']=='TRANSFER' for t in transfers)),
        hits=[dict(cost=k,n=len(b),avg_gross_gain=mean(x['gross_gain'] for x in b),avg_net_gain=mean(x['net_gain'] for x in b),paid_off=mean(x['net_gain']>0 for x in b)) for k in sorted({x['cost'] for x in hits}) if (b:=[x for x in hits if x['cost']==k])],
        captain=dict(n=sum(x['weeks'] for x in capt),average_regret=sum(x['regret'] for x in capt)/sum(x['weeks'] for x in capt) if capt else None,average_bonus=sum(x['bonus'] for x in capt)/sum(x['weeks'] for x in capt) if capt else None),
        chips=[dict(action=k,n=len(b),avg_net_gain=mean(x['net_gain'] for x in b)) for k in sorted({x['action'] for x in chips}) if (b:=[x for x in chips if x['action']==k])],
        strategies=strategies,calibration=calibration([p for r in records for p in r['risk']]),
        decisions=[dict(gw=r['gw'],horizon=r['horizon'],action=r['action'],chip=r['chip_action'],actual_auto=r['paths']['auto']['net'] if r['paths']['auto'] else None,
                        actual_no_transfer=r['paths']['no_transfers']['net'] if r['paths']['no_transfers'] else None,regret=r['regret']) for r in records])


def build_report(root=DATA,v8_root=V8_DATA):
    report={'schema':SCHEMA,'seasons':{},'note':'Independent reference squads; overlapping horizons are not a season total.'}
    for folder in sorted(Path(root).glob('*')):
        if not folder.is_dir(): continue
        season=folder.name; actuals=actual_docs(Path(v8_root)/season); groups={}
        for mode in ('live','replay'):
            rows=[]; rejected=[]
            for p in sorted((folder/mode).glob('gw*.json')):
                try:
                    doc=read(p)
                    if doc['season']!=season or doc['mode']!=mode or p.name!=f"gw{int(doc['gw']):02d}.json": raise ValueError('Archive path mismatch')
                    rows.append(evaluate_record(doc,actuals))
                except (ValueError,KeyError,TypeError,IndexError,OverflowError) as exc: rejected.append({'file':p.name,'reason':str(exc)})
            groups[mode]=dict(summarise(rows),rejected=rejected)
        report['seasons'][season]=groups
    return report
