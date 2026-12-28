import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import decision_dashboard_v87 as ui
from decision_archive_v87 import summarise


class FakeUI:
    def __init__(self, mode):
        self.mode = mode
        self.values = []
        self.tables = []
        self.charts = []
        self.messages = []
    def subheader(self, s): self.messages.append(s)
    def caption(self, s): self.messages.append(s)
    def info(self, s): self.messages.append(s)
    def warning(self, s): self.messages.append(s)
    def markdown(self, s): self.messages.append(s)
    def divider(self): pass
    def selectbox(self, label, options, **kw): return options[0]
    def radio(self, *args, **kw): return self.mode
    def columns(self, n): return [self] * n
    def metric(self, label, value): self.values.append((label, value))
    def dataframe(self, df, **kw): self.tables.append(df)
    def bar_chart(self, df): self.charts.append(df)
    def expander(self, *args): return self
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def download_button(self, label, data, *args, **kw): self.download = data
    def json(self, *args): raise AssertionError('Raw JSON')
    def write(self, *args): raise AssertionError('Raw write')


class DiagnosticsTests(unittest.TestCase):
    def render(self, report, mode='live'):
        fake = FakeUI(mode)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'report.json'
            if report is not None:
                path.write_text(json.dumps(report), encoding='utf-8')
            with patch.object(ui, 'DATA', Path(d)), patch.dict(sys.modules, {'streamlit': fake}):
                ui.render_decision_dashboard()
            if report is not None:
                self.assertEqual(json.loads(path.read_text()), report)
                if hasattr(fake, 'download'): self.assertEqual(fake.download, path.read_bytes())
        return fake
    def report(self, live=None, replay=None):
        empty = dict(summarise([]), rejected=[])
        return {'seasons': {'2026-27': {'live': live or copy.deepcopy(empty), 'replay': replay or copy.deepcopy(empty)}}}
    def test_missing_report(self):
        self.assertIn('Collecting data', ' '.join(self.render(None).messages))
    def test_reference_squad_limit_is_explicit(self):
        messages = ' '.join(self.render(self.report()).messages)
        self.assertIn('hypothetical squad', messages)
        self.assertIn('not your personal FPL team', messages)
        self.assertIn('reconstructs appearance inputs', messages)
    def test_empty_seasons(self):
        self.assertIn('No frozen decisions', ' '.join(self.render({'seasons': {}}).messages))
    def test_empty_live(self):
        f = self.render(self.report())
        self.assertIn(('Captured decisions', '0'), f.values)
        self.assertIn(('Decision agreement', '—'), f.values)
        self.assertFalse(f.charts)
    def test_pending_replay_separate(self):
        r = dict(summarise([]), rejected=[], captured=1, pending=1, decisions=[dict(gw=12,horizon=[12],action='TRANSFER',chip='Wildcard',actual_auto=None,actual_no_transfer=None,regret=None)])
        doc = self.report(replay=r)
        f = self.render(doc, 'replay')
        self.assertIn(('Pending', '1'), f.values)
        self.assertEqual(f.tables[-1].iloc[0]['Status'], 'Pending')
        self.assertEqual(f.tables[-1].iloc[0]['AI net points'], '—')
        self.assertIn(('Captured decisions', '0'), self.render(doc).values)
    def test_formatting(self):
        self.assertEqual(ui.fmt(None), '—')
        self.assertEqual(ui.fmt(float('nan')), '—')
        self.assertEqual(ui.fmt(0,'percent'), '0%')
        self.assertEqual(ui.fmt(-2), '-2.00')
        self.assertEqual(ui.fmt(.75,'percent'), '75%')
    def test_populated_report(self):
        r = dict(summarise([]), rejected=[dict(file='bad.json', reason='Invalid')], captured=1,evaluated=1,average_gain=-2,average_regret=3)
        r['transfer'] = dict(n=1,correct_rate=0,tie_n=0,average_chosen_gain=-2,roll_n=1,transfer_n=0)
        r['captain'] = dict(n=1,average_regret=3,average_bonus=0)
        r['strategies'] = [dict(strategy='Auto',reference='Baseline',n=1,avg_net=50,avg_gain=-2,win_rate=0),dict(strategy='Chip',reference='Ordinary',n=1,avg_net=60,avg_gain=5,win_rate=1)]
        r['calibration'] = [dict(family='transfer',n=1,raw_brier=.25,interval_coverage=1,gain_bias=0,walk_forward_n=0,walk_forward_raw_brier=None,walk_forward_calibrated_brier=None,bins=[dict(bin='40–60%',n=1,mean_pred=.5,win_rate=0)])]
        r['decisions'] = [dict(gw=12,horizon=[12],action='ROLL',chip=None,actual_auto=0,actual_no_transfer=2,regret=2)]
        r['hits'] = [dict(cost=4,n=1,avg_gross_gain=3,avg_net_gain=-1,paid_off=0)]
        r['chips'] = [dict(action='SAVE',n=1,avg_net_gain=0)]
        r['chip_counterfactuals'] = [dict(chip='Wildcard',horizon_weeks=1,n=1,avg_gain=-2,win_rate=0)]
        f = self.render(self.report(live=r))
        self.assertIn(('Decision agreement','0%'), f.values)
        self.assertIn(('Average captain bonus (pts)','+0.00'), f.values)
        self.assertIn(('Walk-forward calibrated Brier','—'), f.values)
        self.assertEqual(len(f.charts),3)
        self.assertEqual(len(f.tables),7)
        archive = next(t for t in f.tables if 'Status' in t.columns)
        self.assertEqual(archive.iloc[0]['Status'],'Evaluated')
        self.assertEqual(archive.iloc[0]['AI net points'],'0.00')
        self.assertIn('Some records failed', ' '.join(f.messages))


if __name__ == '__main__': unittest.main()
