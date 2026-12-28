"""V8.3.3 offline contracts; baseline fingerprints from V8.3.2."""
import ast, hashlib, unittest
from pathlib import Path
SOURCE = Path(__file__).with_name('app.py').read_text(encoding='utf-8')
TREE = ast.parse(SOURCE)
def canonical(n):
    if isinstance(n, ast.AST): return (type(n).__name__, tuple((k,canonical(v)) for k,v in ast.iter_fields(n) if k!='type_params'))
    if isinstance(n,list): return tuple(canonical(v) for v in n)
    return n
def sorted_digest(nodes):
    return hashlib.sha256('\n'.join(sorted(repr(canonical(n)) for n in nodes)).encode()).hexdigest()
def calls(names):
    return [n for n in ast.walk(TREE) if isinstance(n,ast.Call) and (getattr(n.func,'id',None) in names or getattr(n.func,'attr',None) in names)]

class ProfessionalDarkTests(unittest.TestCase):
    def test_functions_unchanged(self):
        nodes=[n for n in ast.walk(TREE) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name!='stadium_background_css']
        self.assertEqual(sorted_digest(nodes), '8c8317ea16e6ae8705187af9032d6a46d652a059deab2a37be50f8e837372e73')
    def test_engine_calls_unchanged(self):
        self.assertEqual(sorted_digest(calls({'player_prediction', 'join_actuals', 'smart_transfer_plan', 'update_estimated_ft', 'player_fixture_xp', 'configure_projection_context', 'build_applied_plan_preview', 'selected_plan_for_preview', 'configure_availability_context', 'team_rating', 'reset_draft', 'configure_calibration', 'render_learning_dashboard', 'transfer_history_candidates', 'projected_minutes', 'valid_squad', 'clear_pitch_actions', 'refresh_draft_player_data', 'attach_recent_minutes', 'attach_verified_availability_reports', 'validate_snapshots', 'optimise_chip_v821', 'best_lineup', 'preview_scheduled_plan'})), '7ef39458cfce64134ef37380d4a352c3209692f6970148ea0074d6ea2a6cd662')
    def test_input_widgets_unchanged(self):
        self.assertEqual(sorted_digest(calls({'checkbox', 'selectbox', 'number_input', 'popover', 'toggle', 'form_submit_button', 'slider', 'multiselect', 'text_input'})), '831f092b0a496c8f46de62e862e4a2c66f098432b05cdbbe4e203a6548e96acc')
    def test_session_state_writes_unchanged(self):
        nodes=[n for n in ast.walk(TREE) if isinstance(n,(ast.Assign,ast.AugAssign,ast.AnnAssign)) and any('st.session_state' in ast.unparse(x) for x in (n.targets if isinstance(n,ast.Assign) else [n.target]))]
        self.assertEqual(sorted_digest(nodes), '64000d5daf71186bc3a1c661ef7875f8d1218c804c4f3e06dd8ef87d74dbff97')
    def test_navigation_labels_preserve_values(self):
        nav=next(n for n in calls({'radio'}) if any(k.arg=='key' and ast.literal_eval(k.value)=='v831_navigation' for k in n.keywords if isinstance(k.value,ast.Constant)))
        values=ast.literal_eval(nav.args[1])
        labels=eval(compile(ast.Expression(next(k.value for k in nav.keywords if k.arg=='format_func')), '<labels>', 'eval'))
        self.assertEqual(values,['My Team','Smart Transfers','Wildcard / Free Hit'])
        self.assertEqual([labels(x) for x in values],['Overview','Transfers','Chips'])
    def test_dark_theme_and_decision(self):
        self.assertNotIn('_stadium_css = stadium_background_css()',SOURCE)
        self.assertIn('background:#0d1117!important;background-image:none!important', SOURCE)
        self.assertIn('key="v833_decision"', SOURCE)
        self.assertIn('key="v83_apply"',SOURCE)
        self.assertIn('def clickable_pitch(',SOURCE)
        self.assertIn('Alternative plans & weekly schedule',SOURCE)

if __name__=='__main__': unittest.main()
