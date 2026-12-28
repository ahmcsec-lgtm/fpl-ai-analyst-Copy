"""V8.3.3 offline UI contracts; assert user-visible behavior, not brittle file hashes."""
import ast, hashlib, unittest
from pathlib import Path
SOURCE = Path(__file__).with_name('app.py').read_text(encoding='utf-8')
TREE = ast.parse(SOURCE)
def canonical(n):
    if isinstance(n, ast.AST): return (type(n).__name__, tuple((k,canonical(v)) for k,v in ast.iter_fields(n) if k!='type_params'))
    if isinstance(n,list): return tuple(canonical(v) for v in n)
    return n
def sorted_digest(nodes):
    return hashlib.sha256('\\n'.join(sorted(repr(canonical(n)) for n in nodes)).encode()).hexdigest()
def calls(names):
    return [n for n in ast.walk(TREE) if isinstance(n,ast.Call) and (getattr(n.func,'id',None) in names or getattr(n.func,'attr',None) in names)]

class ProfessionalDarkTests(unittest.TestCase):
    def test_core_renderers_remain_defined(self):
        defined={n.name for n in ast.walk(TREE) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
        self.assertTrue({'clickable_pitch','transfer_faces_html','pitch','pitch_player_card'}.issubset(defined))
    def test_engine_integration_remains_wired(self):
        called={getattr(n.func,'id',None) or getattr(n.func,'attr',None) for n in ast.walk(TREE) if isinstance(n,ast.Call)}
        self.assertTrue({'smart_transfer_plan','best_lineup','optimise_chip_v821',
                         'configure_projection_context','configure_availability_context',
                         'configure_calibration','attach_verified_availability_reports',
                         'update_estimated_ft','preview_scheduled_plan'}.issubset(called))
        self.assertEqual(len(calls({'smart_transfer_plan'})),1)
    def test_input_controls_remain_present(self):
        widgets={getattr(n.func,'attr',None) for n in ast.walk(TREE) if isinstance(n,ast.Call)}
        self.assertTrue({'radio','segmented_control','selectbox','number_input','checkbox',
                         'text_input','form_submit_button','popover'}.issubset(widgets))
    def test_owner_gate_uses_constant_time_password_check(self):
        self.assertIn('st.secrets.get("APP_PASSWORD"',SOURCE)
        self.assertIn('hmac.compare_digest(_entered_password, _app_password)',SOURCE)
        self.assertIn('st.session_state.get("_ajk_authenticated", False)',SOURCE)
        self.assertIn('st.session_state["_ajk_authenticated"] = True',SOURCE)
        self.assertIn('st.stop()',SOURCE)
    def test_navigation_labels_preserve_values(self):
        nav=next(n for n in calls({'radio'}) if any(k.arg=='key' and isinstance(k.value,ast.Constant) and k.value.value=='v831_navigation' for k in n.keywords))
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
