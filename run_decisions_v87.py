"""Offline replay and scheduled reference-squad capture. No user account access.
Run as a separate process: frozen projection adapters never touch Streamlit.
"""
import argparse
from contextlib import ExitStack
from copy import deepcopy
from datetime import timezone
from pathlib import Path
from unittest.mock import patch
import math
import fpl_engine as e
import chip_strategy_v86 as chips
from fast_greedy_v821 import fast_greedy
from decision_archive_v87 import (DATA, V8_DATA, atomic_json, build_report, new_record,
    read, stamp, now, archive, digest, baseline, session, get, season_of, prior_rows)
from learning_foundation import collect_actuals, ROOT

CONFIG=dict(budget=1000, ft=1, beam_width=4, candidate_count=5, max_transfers=2,
            allow_hits=True, milp_seeds=False, use_milp=False)


def frozen_inputs(players, weeks, xp, minutes, appearances, availability, fixtures, prior, config=None):
    cfg={**CONFIG, **(config or {})}
    # Keep only public, relevant information; projections and prices frozen.
    market=[]
    for p in players:
        pid=int(p['id']); row={k:p[k] for k in ('id','element_type','team','now_cost','status','web_name','form') if k in p}
        row.update(id=pid,element_type=int(p['element_type']),team=int(p['team']),now_cost=int(p['now_cost']))
        row['selling_price']=row['now_cost']
        row['xp']={str(g):float(xp[pid,g]) for g in weeks}
        row['mins']={str(g):float(minutes[pid,g]) for g in weeks}
        row['appearance']={str(g):float(appearances[pid,g]) for g in weeks}
        row['availability']={str(g):float(availability[pid,g]) for g in weeks}
        market.append(row)
    return dict(weeks=list(weeks), players=market, fixtures=[dict(gw=g,club=t,count=len(f)) for (g,t),f in sorted(fixtures.items()) if g in weeks],
                prior={str(k):float(v) for k,v in prior.items()},config=cfg)


def from_forecast(doc, v8_folder):
    """Archived forecasts have one GW only, not the original full input state."""
    g=int(doc['gw']); cutoff=stamp(doc['captured_utc'])
    if cutoff>=stamp(doc['deadline_utc']): raise ValueError('Late forecast')
    if stamp(doc.get('input_started_utc',doc['captured_utc']))>cutoff: raise ValueError('Bad forecast timestamps')
    players=[]; xp={}; mins={}; ap={}; av={}
    for r in doc['rows']:
        pid=int(r['player_id']); f=r['features']; cost=int(f['now_cost']); status=f.get('status') or 'a'
        players.append(dict(id=pid,element_type=int(r['position']),team=int(r['team_id']),now_cost=cost,status=status,web_name=r['name'],form=f.get('form') or 0))
        xp[pid,g]=max(0.,float(r['predicted_xp'])); mins[pid,g]=float(r['expected_minutes_per_match'])
        chance=f.get('chance_of_playing_next_round'); avail=0. if status in ('i','s','u','n') and chance is None else float(chance)/100 if chance is not None else 1.
        av[pid,g]=max(0.,min(1.,avail)); proxy=min(.985,.16+.84*(max(0.,min(90.,mins[pid,g]))/90)**.60) if mins[pid,g]>.05 else 0.
        p=min(proxy,av[pid,g]); ap[pid,g]=1-(1-p)**int(r['fixtures_count'])
        if ap[pid,g]<=0: xp[pid,g]=0.
    prior=baseline(archive(v8_folder,'actuals'),g,cutoff)
    return frozen_inputs(players,[g],xp,mins,ap,av,e.fixture_lookup(doc['fixtures']),prior)


def run_case(inputs):
    """Compare bounded policies from one frozen hypothetical £100m squad.
    Never query future outcomes. No historical model-version claims for ablations.
    """
    players=deepcopy(inputs['players']); weeks=inputs['weeks']; cfg=inputs['config']; g=weeks[0]
    fixtures={(r['gw'],r['club']):[{}]*r['count'] for r in inputs['fixtures']}
    prior=inputs['prior']; market={p['id']:p for p in players}
    if len(market)!=len(players): raise ValueError('Duplicate input player')
    for p in players:
        for k in ('xp','mins','appearance','availability'):
            if set(p[k])!=set(map(str,weeks)) or not all(math.isfinite(v) for v in p[k].values()): raise ValueError('Invalid frozen projections')
        if any(not 0<=v<=1 for k in ('appearance','availability') for v in p[k].values()): raise ValueError('Invalid probabilities')
    # Initial squad is selected using only prior finalized points (or zero if
    # no prior data). The current forecast is NOT used to build the initial squad.
    reference=fast_greedy(players,[g],{(p['id'],g):prior.get(str(p['id']),0.) for p in players},cfg['budget'],time_limit=5,max_iterations=4)
    squad=reference['squad']; bank=cfg['budget']-sum(p['now_cost'] for p in squad)
    def value(p,g,k): return p[k][str(weeks[0] if g is None else g)]
    with ExitStack() as stack:
        stack.enter_context(patch.object(e,'player_fixture_xp',side_effect=lambda p,g,*a:value(p,g,'xp')))
        stack.enter_context(patch.object(e,'projected_minutes',side_effect=lambda p,g=None:value(p,g,'mins')))
        stack.enter_context(patch.object(e,'estimated_appearance_probability',side_effect=lambda p,g,*a,**kw:value(p,g,'appearance')))
        stack.enter_context(patch.object(e,'availability',side_effect=lambda p,g=None:value(p,g,'availability')))
        args=dict(free_transfers=cfg['ft'],beam_width=cfg['beam_width'],candidate_count=cfg['candidate_count'],max_transfers=cfg['max_transfers'],allow_hits=cfg['allow_hits'],milp_seeds=cfg['milp_seeds'],decision_audit=True)
        r=e.smart_transfer_plan(squad,players,weeks,fixtures,bank,strategy='Auto AI',**args)
        a=r['decision_audit']; paths=a['paths']; risk=[dict(x,family='transfer') for x in a['risk_pairs']]
        strategies=['auto','no_transfers','xp_only','no_risk_ablation','no_timing_ablation']
        if a['risk_status']!='active': strategies.remove('no_timing_ablation')
        for label in ('Safe','Balanced','Aggressive'):
            result=e.smart_transfer_plan(squad,players,weeks,fixtures,bank,strategy=label,**args)
            paths[label.lower()]=result['decision_audit']['paths']['auto']; strategies.append(label.lower())
        paths['captain_xp']=deepcopy(paths['auto'])
        for row in paths['captain_xp']:
            row['captain'],row['vice']=sorted(row['xi'],key=lambda pid:(-value(market[pid],row['gw'],'xp'),pid))[:2]
        strategies.append('captain_xp')
        chip_action=None; chip_error=None
        try:
            c=chips.analyse(squad,players,weeks,fixtures,bank,cfg['ft'],'Auto AI',list(chips.CHIPS),baseline=r['plan'],use_milp=cfg['use_milp'],timeout=45,decision_audit=True,max_transfers=cfg['max_transfers'],allow_hits=cfg['allow_hits'])
            paths['chip_baseline']=c['decision_audit']; chip_action=c['action']
            if chip_action=='SAVE': paths['chip_policy']=deepcopy(paths['chip_baseline'])
            elif chip_action in chips.CHIPS:
                candidate=c['candidate']['decision_audit']['candidate']; suffix_start=candidate[-1]['gw']
                paths['chip_policy']=candidate+[w for w in paths['chip_baseline'] if w['gw']>suffix_start]
            if 'chip_policy' in paths: strategies+=['chip_baseline','chip_policy']
            for i,row in enumerate(c['rows']):
                cand,ref=f'chip_{i}',f'chip_ref_{i}'
                paths[cand]=row['decision_audit']['candidate']; paths[ref]=row['decision_audit']['reference']
                risk.append(dict(candidate=cand,reference=ref,risk=row['risk'],family=row['chip']))
        except (TimeoutError,ValueError,KeyError) as exc:
            chip_error=type(exc).__name__+': '+str(exc)
    nohit=[k for k in paths if k in ('ROLL','ONE','TWO','THREE','no_transfers','auto','xp_only') and not sum(w['hits'] for w in paths[k])]
    ref=max(nohit,key=lambda k:sum(w['projected_net_xp'] for w in paths[k]))
    return dict(weeks=weeks,paths=paths,strategies=strategies,risk_pairs=risk,action=r['action'],chip_action=chip_action,chip_error=chip_error,
        positions={str(p['id']):p['element_type'] for p in players},clubs={str(p['id']):p['team'] for p in players},
        initial_squad=[p['id'] for p in squad],initial_bank=bank,initial_ft=cfg['ft'],no_hit_reference=ref)


def replay_archives(root=DATA,v8_root=V8_DATA):
    for folder in sorted(Path(v8_root).glob('*')):
        if not folder.is_dir(): continue
        for doc in archive(folder,'forecasts'):
            gw=int(doc['gw']); dest=Path(root)/folder.name/'replay'/f'gw{gw:02d}.json'
            if dest.exists(): continue
            if doc.get('season')!=folder.name: raise ValueError('Forecast season mismatch')
            inputs=from_forecast(doc,folder); case=run_case(inputs)
            record=new_record('replay',folder.name,gw,doc['captured_utc'],doc['deadline_utc'],inputs,case,source={'forecast_engine':doc.get('engine_commit'),'kind':'archived forecast, reconstructed appearance','forecast_sha256':digest(doc)})
            atomic_json(dest,record,once=True); print('Replayed',folder.name,gw,flush=True)


def capture_live(s,root=DATA,v8_root=V8_DATA,window=24,horizon=3):
    started=now(); boot=get(s,'bootstrap-static/'); events=boot['events']; season=season_of(events)
    upcoming=sorted((x for x in events if stamp(x['deadline_time'])>started),key=lambda x:stamp(x['deadline_time']))
    if not upcoming: return
    event=upcoming[0]; gw=int(event['id']); deadline=stamp(event['deadline_time']); dest=Path(root)/season/'live'/f'gw{gw:02d}.json'
    if dest.exists() or (deadline-started).total_seconds()>window*3600: return
    raw=get(s,'fixtures/')
    # Avoid a cross-half case: V8.6 chip inventories change at GW20.
    weeks=list(range(gw,min(gw+horizon,chips.half_end(gw)+1)))
    players=[p for p in boot['elements'] if int(p.get('now_cost',0))>0]
    fixtures=e.fixture_lookup(raw); folder=Path(v8_root)/season
    e.configure_projection_context(boot['teams'],raw); e.configure_availability_context(events,gw)
    report=ROOT/'availability_reports.json'
    if report.exists():
        reports=read(report); reports=reports.get('reports',[]) if isinstance(reports,dict) else reports
        e.attach_verified_availability_reports(players,boot['teams'],reports,started)
    e.configure_calibration(prior_rows(folder,gw,started),gw)
    xp={}; mins={}; ap={}; av={}
    for p in players:
        pid=int(p['id'])
        for g in weeks:
            xp[pid,g]=max(0.,e.player_fixture_xp(p,g,fixtures)); mins[pid,g]=e.projected_minutes(p,g)
            ap[pid,g]=e.estimated_appearance_probability(p,g,fixtures,None,xp[pid,g]); av[pid,g]=e.availability(p,g)
            if ap[pid,g]<=0: xp[pid,g]=0.
    inputs=frozen_inputs(players,weeks,xp,mins,ap,av,fixtures,baseline(archive(folder,'actuals'),gw,started))
    case=run_case(inputs)
    record=new_record('live',season,gw,started.isoformat(),event['deadline_time'],inputs,case,source={'kind':'public API reference squad','deadline_window_hours':window,'bootstrap_sha256':digest(boot),'fixtures_sha256':digest(raw)})
    atomic_json(dest,record,once=True); print('Captured',season,gw,flush=True)


def main():
    p=argparse.ArgumentParser(); p.add_argument('mode',choices=['replay','capture','evaluate','weekly']); p.add_argument('--window-hours',type=int,default=24); p.add_argument('--horizon',type=int,default=3); p.add_argument('--root',type=Path,default=DATA); p.add_argument('--v8-root',type=Path,default=V8_DATA); args=p.parse_args()
    if not 1<=args.window_hours<=72 or not 1<=args.horizon<=6: p.error('Invalid capture window/horizon')
    if args.mode in ('capture','weekly'):
        with session() as s:
            boot=get(s,'bootstrap-static/'); collect_actuals(s,boot['events'],args.v8_root/season_of(boot['events'])); capture_live(s,args.root,args.v8_root,args.window_hours,args.horizon)
    if args.mode in ('replay','weekly'): replay_archives(args.root,args.v8_root)
    atomic_json(args.root/'report.json',build_report(args.root,args.v8_root)); print('Report written',args.root/'report.json')
if __name__=='__main__': main()
