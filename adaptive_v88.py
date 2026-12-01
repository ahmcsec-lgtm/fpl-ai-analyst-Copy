"""V8.8: bounded adaptive research models, isolated from the production planner.
All training examples must have immutable pre-deadline predictions and resolved outcomes.
Research promotion is separate from production activation: no live engine mutations.
"""
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
import math
import json
from decision_archive_v87 import DATA as V87, V8_DATA, actual_docs, evaluate_record, atomic_json, digest, stamp

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data'/'learning_v88'
ML=ROOT/'data'/'learning_v81'/'forecasts'
SPECS={
    'xp': {'min_rows':1000,'grid':[0.,.125,.25,.375,.5],'default':0.,'loss':'mae'},
    'minutes': {'min_rows':1000,'grid':[0.,.125,.25,.375,.5],'default':0.,'loss':'mae'},
    'risk': {'min_rows':12,'grid':[-.15,-.1,-.05,0.,.05,.1,.15],'default':0.,'loss':'brier'},
    'threshold': {'min_rows':12,'grid':[0.,.5,1.,1.5,2.],'default':0.,'loss':'regret'},
}
MIN_TRAIN_GWS=8
MIN_TEST_GWS=4
MIN_PROSPECTIVE_GWS=4
MIN_IMPROVEMENT=.03

def now(): return datetime.now(timezone.utc)
def load(path): return json.loads(Path(path).read_text(encoding='utf-8'))
def finite(*values): return all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) for v in values)
def group_key(r): return (r['season'],r['gw'])
def count_gws(rows): return len({group_key(r) for r in rows})
def valid_row(r):
    return (finite(r['base'],r['target'],r.get('alternative',0.)) and
            stamp(r['cutoff'])<stamp(r['resolved']))
def collect(v8=V8_DATA, ml=ML, v87=V87):
    rows={k:[] for k in SPECS}; rejected=[]
    for folder in sorted(Path(v8).glob('*')):
        if not folder.is_dir(): continue
        season=folder.name
        try: actual=actual_docs(folder)
        except (ValueError,KeyError,TypeError) as e:
            rejected.append(f'{season}: {e}'); continue
        for path in sorted((Path(ml)/season).glob('gw*.json')):
            try:
                doc=load(path); gw=int(doc['gw']); a=actual.get(gw)
                if not a: continue
                base=load(folder/'forecasts'/path.name)
                cutoff=stamp(doc['captured_utc']); deadline=stamp(a['deadline_utc']); resolved=stamp(a['observed_utc'])
                if not (doc['season']==base['season']==season and gw==int(base['gw']) and path.name==f'gw{gw:02d}.json' and stamp(base['captured_utc'])==stamp(doc['v8_captured_utc']) and stamp(base['captured_utc'])<=cutoff<deadline<resolved and stamp(doc['deadline_utc'])==stamp(base['deadline_utc'])==deadline): raise ValueError('Forecast provenance or time mismatch')
                stats={int(x['id']):x['stats'] for x in a['elements']}; original={int(x['player_id']):x for x in base['rows']}
                seen=set(); pending=[]
                for r in doc['rows']:
                    pid=int(r['player_id']); b=original.get(pid); s=stats.get(pid)
                    if pid in seen: raise ValueError('Duplicate forecast player')
                    seen.add(pid)
                    if not b or not s or r['fixtures_count']!=1 or b['fixtures_count']!=1: continue
                    common=dict(season=season,gw=gw,id=str(pid),cutoff=cutoff.isoformat(),resolved=resolved.isoformat())
                    for key,bk,mk,ak,ok in [('xp','v8_xp','ml_xp','total_points','predicted_xp'),('minutes','v8_minutes','ml_minutes','minutes','expected_minutes_per_match')]:
                        x,y,z=r.get(bk),r.get(mk),s.get(ak)
                        if not finite(x,y,z) or abs(x-float(b[ok]))>1e-8: continue
                        if key=='minutes' and not all(0<=v<=90 for v in (x,y,z)): continue
                        pending.append((key,dict(common,base=x,alternative=y,target=z)))
                for key,r in pending: rows[key].append(r)
            except (OSError,ValueError,KeyError,TypeError,IndexError) as e: rejected.append(f'{season}/{path.name}: {e}')
        # Live only. Replay is not prospective decision evidence.
        for path in sorted((Path(v87)/season/'live').glob('gw*.json')):
            try:
                doc=load(path); gw=int(doc['gw'])
                if doc['mode']!='live' or doc['season']!=season or path.name!=f'gw{gw:02d}.json': raise ValueError('Decision provenance mismatch')
                result=evaluate_record(doc,actual); cutoff=stamp(doc['generated_utc']).isoformat()
                decision_rows=[]
                for r in result['risk']:
                    # Same family and same named transfer comparison only; avoid chip/duplicate pooling.
                    if r['family']!='transfer' or r['candidate']!='best_transfer': continue
                    decision_rows.append(('risk',dict(season=season,gw=gw,id='transfer',cutoff=cutoff,resolved=r['resolved_utc'],base=r['p'],target=r['win'])))
                t=result['transfer']; paths=result['paths']; case=doc['case']
                if t and paths['best_transfer'] and paths['best_roll']:
                    # Only learn a conservative veto of champion transfers; no hypothetical new search.
                    edge=sum(w['projected_net_xp'] for w in case['paths']['best_transfer'])-sum(w['projected_net_xp'] for w in case['paths']['best_roll'])
                    resolved=max(stamp(paths[k]['resolved_utc']) for k in ('best_transfer','best_roll')).isoformat()
                    decision_rows.append(('threshold',dict(season=season,gw=gw,id='transfer',cutoff=cutoff,resolved=resolved,base=edge,target=t['delta'],alternative=int(t['chosen']=='TRANSFER'))))
                for key,r in decision_rows: rows[key].append(r)
            except (OSError,ValueError,KeyError,TypeError,IndexError) as e: rejected.append(f'{season}/{path.name}: {e}')
    return rows,rejected

def predict(key,r,param):
    if key in ('xp','minutes'):
        v=(1-param)*r['base']+param*r['alternative']
        return min(90.,max(0.,v)) if key=='minutes' else v
    if key=='risk': return min(1.,max(0.,r['base']+param))
    return int(bool(r['alternative']) and (param==0 or r['base']>=param))

def loss(key,r,param):
    p=predict(key,r,param); y=r['target']
    if key=='threshold': return max(0.,y)-p*y
    if key=='risk': return (p-y)**2
    return abs(p-y)

def weekly_loss(key, rows, param):
    groups=defaultdict(list)
    for r in rows: groups[group_key(r)].append(loss(key,r,param))
    return mean(mean(v) for v in groups.values()) if groups else None

def fit(key,rows):
    # Fixed small grid and deterministic preference for unchanged model on ties.
    default=SPECS[key]['default']
    return min(SPECS[key]['grid'],key=lambda p:(weekly_loss(key,rows,p),abs(p-default),p)) if rows else default

def eligible(key,rows): return len(rows)>=SPECS[key]['min_rows'] and count_gws(rows)>=MIN_TRAIN_GWS

def evaluate(key,rows,asof):
    # Explicit cutoffs; group by season/GW and train only on outcomes resolved before the earliest test cutoff.
    # Never mix seasons: player ids and scoring rules can change.
    rows=[r for r in rows if valid_row(r) and stamp(r['resolved'])<=asof]
    if rows:
        season=max(r['season'] for r in rows); rows=[r for r in rows if r['season']==season]
    groups=defaultdict(list)
    for r in rows: groups[group_key(r)].append(r)
    folds=[]; default=SPECS[key]['default']
    for g,test in sorted(groups.items(),key=lambda x:min(stamp(r['cutoff']) for r in x[1])):
        cutoff=min(stamp(r['cutoff']) for r in test)
        prior=[r for r in rows if group_key(r)!=g and stamp(r['cutoff'])<cutoff and stamp(r['resolved'])<cutoff]
        if not eligible(key,prior): continue
        param=fit(key,prior)
        folds.append(dict(season=g[0],gw=g[1],n=len(test),train_n=len(prior),train_gws=count_gws(prior),param=param,champion_loss=weekly_loss(key,test,default),challenger_loss=weekly_loss(key,test,param)))
    base=mean(f['champion_loss'] for f in folds) if folds else None
    cand=mean(f['challenger_loss'] for f in folds) if folds else None
    improvement=(base-cand)/base if base is not None and base>0 else None
    # Require consistency across independent GW groups, not thousands of correlated player rows.
    wins=sum(f['challenger_loss']<f['champion_loss'] for f in folds)
    ready=(eligible(key,rows) and len(folds)>=MIN_TEST_GWS and improvement is not None and improvement>=MIN_IMPROVEMENT and wins>=math.ceil(.75*len(folds)))
    return dict(rows=len(rows),gws=count_gws(rows),parameter=fit(key,rows) if eligible(key,rows) else default,folds=folds,validation_gws=len(folds),champion_loss=base,challenger_loss=cand,relative_improvement=improvement,validation_pass=ready,season=rows[0]['season'] if rows else None)

def update_registry(key,metric,rows,old,asof):
    """Freeze challenger; subsequent resolved GWs are out-of-sample. Research registry only."""
    default=SPECS[key]['default']; state=dict(old or {})
    if state.get('season')!=metric['season']:
        state={}
    state.setdefault('champion',default); state.setdefault('status','COLLECTING'); state['season']=metric['season']
    # A candidate is fixed before its forward validation inputs, not refitted on test rows.
    if state.get('candidate') is not None:
        since=stamp(state['frozen_utc'])
        test=[r for r in rows if r['season']==state['season'] and valid_row(r) and stamp(r['cutoff'])>since and stamp(r['resolved'])<=asof]
        p=state['candidate']; b=state['champion']; n=count_gws(test)
        state['prospective_gws']=n
        if n>=MIN_PROSPECTIVE_GWS:
            bl=weekly_loss(key,test,b); cl=weekly_loss(key,test,p)
            groups=defaultdict(list)
            for r in test: groups[group_key(r)].append(r)
            wins=sum(weekly_loss(key,v,p)<weekly_loss(key,v,b) for v in groups.values())
            state['prospective_baseline_loss']=bl; state['prospective_candidate_loss']=cl
            if bl>0 and cl<=bl*(1-MIN_IMPROVEMENT) and wins>=math.ceil(.75*n):
                state.update(previous=b,champion=p,status='RESEARCH_PROMOTED',promoted_utc=asof.isoformat())
            else: state['status']='REJECTED'
            state.pop('candidate'); state.pop('frozen_utc')
        return state
    if state.get('status')=='RESEARCH_PROMOTED':
        since=stamp(state['promoted_utc']); test=[r for r in rows if r['season']==state['season'] and valid_row(r) and stamp(r['cutoff'])>since and stamp(r['resolved'])<=asof]
        if count_gws(test)>=MIN_PROSPECTIVE_GWS:
            # Monitor the latest four completed GW groups; compare with the saved predecessor.
            latest=sorted({group_key(r) for r in test})[-MIN_PROSPECTIVE_GWS:]; test=[r for r in test if group_key(r) in latest]
            if weekly_loss(key,test,state['champion'])>weekly_loss(key,test,state['previous'])*1.05+1e-9:
                state.update(champion=state['previous'],status='ROLLED_BACK',rollback_utc=asof.isoformat())
        return state
    if metric['validation_pass'] and metric['parameter']!=state['champion']:
        # After rejection/rollback demand new evidence rather than immediately retrying the same sample.
        signature=digest([(r['season'],r['gw'],r['id'],r['resolved'],r['target']) for r in rows])
        if signature!=state.get('evidence_signature'):
            state.update(candidate=metric['parameter'],frozen_utc=asof.isoformat(),status='SHADOW_VALIDATION',prospective_gws=0,evidence_signature=signature)
    return state

def train(root=DATA, *, v8=V8_DATA, ml=ML, v87=V87, asof=None):
    asof=asof or now(); root=Path(root); rows,rejected=collect(v8,ml,v87)
    path=root/'report.json'; old=load(path) if path.exists() else {}
    if old and stamp(old['generated_utc'])>asof: raise ValueError('Cannot rewind model registry')
    models={}
    for key,data in rows.items():
        data=[r for r in data if valid_row(r) and stamp(r['resolved'])<=asof]
        metric=evaluate(key,data,asof)
        state=update_registry(key,metric,data,old.get('models',{}).get(key,{}).get('registry'),asof)
        models[key]=dict(metric,registry=state)
    report=dict(schema=1,generated_utc=asof.isoformat(),production='V8.7.1 unchanged',mode='SHADOW_ONLY',models=models,rejected=rejected)
    atomic_json(path,report); return report

if __name__=='__main__':
    r=train(); print('V8.8 shadow research:',[(k,v['rows'],v['gws'],v['registry']['status']) for k,v in r['models'].items()])
