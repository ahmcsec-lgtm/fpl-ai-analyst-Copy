import tempfile, unittest, json
from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone
from unittest.mock import patch
from decision_archive_v87 import *
from run_decisions_v87 import frozen_inputs, run_case, from_forecast, capture_live
import fpl_engine as e
import chip_strategy_v86 as chips
from contextlib import ExitStack
from test_decision_v83 import base,player


def fixture(weeks=(11,)):
    players=base()+[player(16,3,(12,12,12))]; xp={(p['id'],g):p['xp'][g] for p in players for g in weeks}
    mins={k:90 for k in xp}; prob={k:.98 for k in xp}; f={(g,p['team']):[{}] for p in players for g in weeks}
    return frozen_inputs(players,weeks,xp,mins,prob,prob,f,{p['id']:3 for p in players})


def line(chip=None,hits=0):
    return dict(gw=11,xi=[1,3,4,5,8,9,10,11,13,14,15],bench=[6,12,7,2],captain=13,vice=14,hits=hits,chip=chip,moves=[])


def stats(): return {i:dict(minutes=90,total_points=3,yellow_cards=0,red_cards=0) for i in range(1,17)}


class ArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs=fixture(); cls.case=run_case(cls.inputs)
        cls.doc=new_record('live','2026-27',11,'2026-11-01T00:00:00Z','2026-11-02T00:00:00Z',cls.inputs,cls.case,generated='2026-11-01T01:00:00Z',engine={'test':True})
    def test_scoring(self):
        pos=self.case['positions']; st=stats()
        self.assertEqual(score_week(line(),st,pos)['net'],36)
        self.assertEqual(score_week(line('Bench Boost'),st,pos)['net'],48)
        self.assertEqual(score_week(line('Triple Captain'),st,pos)['net'],39)
        self.assertEqual(score_week(line(hits=4),st,pos)['net'],32)
    def test_sub_and_captain(self):
        pos=self.case['positions']; st=stats()
        st[1].update(minutes=0,total_points=0); st[13].update(minutes=0,total_points=0); st[3].update(minutes=0,total_points=0); st[14]['total_points']=9
        x=score_week(line(),st,pos); self.assertEqual(x['autosubs'],[6,12,2]); self.assertEqual(x['captain_bonus'],9); self.assertEqual(x['net'],48)
        st[13].update(yellow_cards=1,total_points=-1); x=score_week(line(),st,pos); self.assertEqual(x['captain_bonus'],9); self.assertEqual(x['autosubs'],[6,2]); self.assertEqual(x['net'],44)
    def test_missing_not_zero(self):
        st=stats(); del st[2]
        with self.assertRaises(KeyError): score_week(line(),st,self.case['positions'])
    def test_late_and_tamper(self):
        d=deepcopy(self.doc); d['generated_utc']=d['deadline_utc']
        with self.assertRaises(ValueError): validate_record(d)
        d=deepcopy(self.doc); d['case']['action']='ROLL' if d['case']['action']=='TRANSFER' else 'TRANSFER'
        with self.assertRaises(ValueError): validate_record(d)
    def test_frozen_alternatives(self):
        self.assertTrue({'safe','balanced','aggressive','xp_only','auto','chip_policy'}.issubset(self.case['strategies']))
        self.assertTrue(self.case['risk_pairs']); self.assertTrue(all(x['risk']['samples']==10000 for x in self.case['risk_pairs']))
    def test_actual_evaluation(self):
        a={11:dict(gw=11,observed_utc='2026-11-04T00:00:00Z',deadline_utc='2026-11-02T00:00:00Z',elements=[dict(id=i,stats=v) for i,v in stats().items()])}
        self.assertIsNone(evaluate_record(self.doc,{})['paths']['auto'])
        r=evaluate_record(self.doc,a); self.assertIsNotNone(r['paths']['auto']); self.assertTrue(r['risk']); self.assertEqual(summarise([r])['evaluated'],1)
        self.assertEqual(len(summarise([r])['chip_counterfactuals']),4)
        a[11]['deadline_utc']='2026-10-30T00:00:00Z'
        with self.assertRaises(ValueError): evaluate_record(self.doc,a)
    def test_walk_forward_cutoff(self):
        row=dict(family='transfer',p=.7,win=1,covered=1,predicted_gain=2,delta=1,mode='live',gw=1,generated_utc='2026-01-01T01:00:00Z',input_cutoff_utc='2026-01-01T00:00:00Z',resolved_utc='2026-01-10T00:00:00Z')
        later=dict(row,gw=2,input_cutoff_utc='2026-01-05T00:00:00Z',generated_utc='2026-01-05T01:00:00Z',resolved_utc='2026-01-06T00:00:00Z')
        self.assertEqual(calibration([row,later],min_prior=1)[0]['walk_forward_n'],0)
        last=dict(later,gw=3,input_cutoff_utc='2026-01-11T00:00:00Z',generated_utc='2026-01-11T01:00:00Z',resolved_utc='2026-01-12T00:00:00Z')
        self.assertEqual(calibration([row,later,last],min_prior=1)[0]['walk_forward_n'],1)
        last['mode']='replay'; self.assertEqual(calibration([row,later,last],min_prior=1)[0]['walk_forward_n'],0)
    def test_immutable_and_report(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); p=root/'2026-27'/'live'/'gw11.json'
            self.assertTrue(atomic_json(p,self.doc,once=True)); self.assertFalse(atomic_json(p,{'bad':True},once=True)); self.assertEqual(read(p),self.doc)
            report=build_report(root,root/'actuals'); self.assertEqual(report['seasons']['2026-27']['live']['pending'],1); self.assertEqual(report['seasons']['2026-27']['replay']['captured'],0)
    def test_replay_forecast_cutoff(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d); p=folder/'actuals'/'gw10.json'; atomic_json(p,dict(gw=10,deadline_utc='2026-10-01T00:00:00Z',observed_utc='2026-11-03T00:00:00Z',elements=[dict(id=1,stats=dict(total_points=99,minutes=90))]))
            row=dict(player_id=1,position=1,team_id=1,name='P',features=dict(now_cost=45,status='a'),predicted_xp=4,expected_minutes_per_match=90,fixtures_count=1)
            doc=dict(gw=11,captured_utc='2026-11-01T00:00:00Z',deadline_utc='2026-11-02T00:00:00Z',rows=[row],fixtures=[])
            self.assertEqual(from_forecast(doc,folder)['prior'],{})
            doc['captured_utc']=doc['deadline_utc']
            with self.assertRaises(ValueError): from_forecast(doc,folder)
    def test_multiweek_audit(self):
        inputs=fixture((11,12)); case=run_case(inputs)
        new_record('live','2026-27',11,'2026-11-01T00:00:00Z','2026-11-02T00:00:00Z',inputs,case,generated='2026-11-01T01:00:00Z',engine={'test':True})
        self.assertTrue(all(len(case['paths'][k])==2 for k in case['strategies']))
    def test_no_deadline_capture(self):
        boot={'events':[{'id':1,'deadline_time':'2026-01-01T00:00:00Z'},{'id':11,'deadline_time':'2026-11-10T00:00:00Z'}]}
        with tempfile.TemporaryDirectory() as d, patch('run_decisions_v87.get',side_effect=[boot,[]]),patch('run_decisions_v87.now',return_value=stamp('2026-11-01T00:00:00Z')):
            capture_live(None,Path(d),Path(d)); self.assertFalse(list(Path(d).glob('**/gw*.json')))
    def test_capture_and_deadline_rejection(self):
        players=base()+[player(16,3,(12,12,12))]
        boot=dict(events=[dict(id=1,deadline_time='2026-08-01T00:00:00Z'),dict(id=11,deadline_time='2026-11-02T00:00:00Z')],elements=players,teams=[])
        raw=[dict(event=11,team_h=i,team_a=i+1,finished=False) for i in range(1,20,2)]
        before=stamp('2026-11-01T12:00:00Z'); after=stamp('2026-11-02T00:00:00Z')
        with tempfile.TemporaryDirectory() as d, ExitStack() as stack:
            root=Path(d); dest=root/'2026-27'/'live'/'gw11.json'
            stack.enter_context(patch.object(e,'configure_projection_context'))
            stack.enter_context(patch.object(e,'configure_availability_context'))
            stack.enter_context(patch.object(e,'attach_verified_availability_reports'))
            stack.enter_context(patch.object(e,'configure_calibration'))
            stack.enter_context(patch.object(e,'player_fixture_xp',side_effect=lambda p,g,*a:p['xp'][g]))
            stack.enter_context(patch.object(e,'projected_minutes',return_value=90))
            stack.enter_context(patch.object(e,'availability',return_value=1.))
            stack.enter_context(patch.object(e,'estimated_appearance_probability',return_value=.98))
            with patch('run_decisions_v87.get',side_effect=[boot,raw]),patch('run_decisions_v87.now',return_value=before),patch('decision_archive_v87.now',return_value=after):
                with self.assertRaises(ValueError): capture_live(None,root,root/'v8',horizon=1)
            self.assertFalse(dest.exists())
            with patch('run_decisions_v87.get',side_effect=[boot,raw]),patch('run_decisions_v87.now',return_value=before),patch('decision_archive_v87.now',return_value=before):
                capture_live(None,root,root/'v8',horizon=1)
            self.assertEqual(validate_record(read(dest))['mode'],'live')
    def test_audit_does_not_change_recommendation(self):
        players=base()+[player(16,3,(12,12,12))]; weeks=[11,12]; fixtures={(g,p['team']):[{}] for g in weeks for p in players}
        with patch.object(e,'player_fixture_xp',side_effect=lambda p,g,*a:p['xp'][g]),patch.object(e,'projected_minutes',return_value=90):
            kwargs=dict(milp_seeds=False,beam_width=4,candidate_count=5,max_transfers=2)
            a=e.smart_transfer_plan(players[:15],players,weeks,fixtures,0,1,'Auto AI',**kwargs)
            b=e.smart_transfer_plan(players[:15],players,weeks,fixtures,0,1,'Auto AI',decision_audit=True,**kwargs)
            b.pop('decision_audit'); self.assertEqual(a,b)
            c=chips.analyse(players[:15],players,weeks,fixtures,0,1,'Auto AI',['Bench Boost','Triple Captain'],baseline=a['plan'],use_milp=False)
            d=chips.analyse(players[:15],players,weeks,fixtures,0,1,'Auto AI',['Bench Boost','Triple Captain'],baseline=a['plan'],use_milp=False,decision_audit=True)
            self.assertEqual(c['action'],d['action'])
            self.assertEqual([r['risk'] for r in c['rows']],[r['risk'] for r in d['rows']])
    def test_illegal_hit_rejected_even_with_matching_hash(self):
        d=deepcopy(self.doc); d['case']['paths']['auto'][0]['hits']+=4; d['case_sha256']=digest(d['case'])
        with self.assertRaises(ValueError): validate_record(d)
if __name__=='__main__': unittest.main()
