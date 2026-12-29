"""Offline UI regression contracts for V8.3.5 (no live API required)."""
import ast
import unittest
from pathlib import Path
from test_ui_v833 import sorted_digest
from test_ui_v832 import FakeStreamlit, BLOCK
SOURCE = Path(__file__).with_name('app.py').read_text(encoding='utf-8')
TREE = ast.parse(SOURCE)

def calls(name):
    return [n for n in ast.walk(TREE) if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == name]

class FinalLayoutTests(unittest.TestCase):
    def test_native_controls(self):
        widgets = {n.args[0].value: n for n in calls('segmented_control')}
        self.assertEqual(set(widgets), {'Page', 'Preview Gameweek', 'Simulation'})
        self.assertEqual(ast.literal_eval(widgets['Page'].args[1]), ['My Team', 'Smart Transfers', 'Wildcard / Free Hit'])
        self.assertEqual(next(k.value.value for k in widgets['Page'].keywords if k.arg=='key'), 'v831_navigation')
        self.assertEqual(next(k.value.value for k in widgets['Simulation'].keywords if k.arg=='key'), 'v831_chip_widget')
        self.assertIn('default=preview_gw', ast.unparse(widgets['Preview Gameweek']))
    def test_duplicate_overview_metrics(self):
        st = FakeStreamlit(dict(loaded_id=42, manager_profile={'name':'Test FC'}, v831_navigation='My Team', bank=26))
        exec(BLOCK, dict(st=st, available_gws=list(range(12,18)), free_transfer_was_edited=lambda:None))
        self.assertFalse(any('Bank £' in c for c in st.captions))
        self.assertFalse(any('· 1 FT' in c for c in st.captions))
        self.assertIn('Preview bank</span>', SOURCE)
        self.assertIn('Preview FT</span>', SOURCE)
    def test_transfer_card(self):
        self.assertLess(SOURCE.index('st.markdown(transfer_faces_html(recommended'), SOURCE.index('gain_col.metric("Transfer vs roll"'))
        self.assertIn('max-width:460px!important', SOURCE)
        self.assertIn('key="v83_apply"', SOURCE)
        self.assertIn('Alternative plans & weekly schedule', SOURCE)
    def test_transfer_card_explains_free_transfer_usage(self):
        self.assertIn('ft_used = min(count, ft_before)', SOURCE)
        self.assertIn('FTs used', SOURCE)
        self.assertIn('FT before →', SOURCE)
    def test_alternative_plan_exposes_tradeoff_components(self):
        self.assertIn('Future FT flexibility', SOURCE)
        self.assertIn('Reversal cost', SOURCE)
        self.assertIn('Early-commitment cost', SOURCE)
        self.assertIn('(decision-score units, not FPL points).', SOURCE)

    def test_chip_toolbar(self):
        self.assertIn('chip_budget_col.markdown', SOURCE)
        self.assertIn('chip_action_col.button', SOURCE)
        self.assertIn('solver_choice = "MILP"', SOURCE)
    def test_command_centre_theme_and_hierarchy(self):
        self.assertIn("color-scheme: dark", SOURCE)
        self.assertIn("Your squad. Your strategy. Every gameweek.", SOURCE)
        self.assertIn("FPL INTELLIGENCE · YOUR SEASON COMMAND CENTRE", SOURCE)
        self.assertIn("Smart Transfer Decision", SOURCE)
        self.assertIn("Chip Strategy Studio", SOURCE)
        self.assertIn(".st-key-v831_navbar", SOURCE)
        self.assertIn("prefers-reduced-motion:reduce", SOURCE)
        self.assertNotIn("Football Intelligence Centre — editorial light theme", SOURCE)

    def test_budget_report_does_not_precede_recommendation(self):
        self.assertLess(SOURCE.index('transfer_title.subheader("Smart Transfer Decision")'),
                        SOURCE.index('st.caption("AI DECISION · RANKED BY THE TRANSFER PLANNER")'))
        self.assertLess(SOURCE.index('st.caption("AI DECISION · RANKED BY THE TRANSFER PLANNER")'),
                        SOURCE.index('with st.expander("Budget & Price Resilience", expanded=False):'))

    def test_core_renderers_remain_available(self):
        names={n.name for n in ast.walk(TREE) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
        self.assertTrue({'clickable_pitch','transfer_faces_html'}.issubset(names))

if __name__ == '__main__': unittest.main()
