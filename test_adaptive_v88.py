import unittest
from datetime import datetime,timedelta,timezone
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
import adaptive_v88 as a

START=datetime(2025,1,1,tzinfo=timezone.utc)
def rows(key,n=20,delay=2):
    out=[]
    for i in range(n):
        t=START+timedelta(days=7*i)
        for j in range(2):
            vals={'xp':(0.,10.,5.),'minutes':(40.,80.,60.),'risk':(.7,0.,1.),'threshold':(.5,1.,-3.)}[key]
            out.append(dict(season='2025-26',gw=i+1,id=str(j),cutoff=t.isoformat(),resolved=(t+timedelta(days=delay)).isoformat(),base=vals[0],alternative=vals[1],target=vals[2]))
    return out

class AdaptiveTests(unittest.TestCase):
    def setUp(self):
        self.p=patch.dict(a.SPECS,{k:dict(v,min_rows=4) for k,v in a.SPECS.items()}); self.p.start(); self.addCleanup(self.p.stop)
        self.end=START+timedelta(days=200)
    def test_insufficient_data(self):
        m=a.evaluate('xp',rows('xp',1),self.end); self.assertFalse(m['validation_pass']); self.assertEqual(m['parameter'],0)
    def test_grouped_walkforward(self):
        m=a.evaluate('xp',rows('xp'),self.end); self.assertTrue(m['validation_pass']); self.assertEqual(m['parameter'],.5); self.assertEqual(m['folds'][0]['train_gws'],8); self.assertEqual(m['folds'][0]['gw'],9)
    def test_unresolved_cutoff(self):
        m=a.evaluate('xp',rows('xp',20,delay=100),self.end); self.assertFalse(m['validation_pass']); self.assertEqual(m['validation_gws'],0)
    def test_no_cross_season_pool(self):
        x=rows('xp',7); y=[dict(r,season='2026-27') for r in x]; self.assertFalse(a.evaluate('xp',x+y,self.end)['validation_pass'])
    def test_all_models_fit(self):
        for key in a.SPECS:
            with self.subTest(key=key): self.assertTrue(a.evaluate(key,rows(key),self.end)['validation_pass'])
    def test_risk_clipped(self):
        self.assertEqual(a.predict('risk',{'base':.99},.15),1.)
    def test_threshold_zero_preserves_champion(self):
        self.assertEqual(a.predict('threshold',{'alternative':1,'base':-1},0),1)
        self.assertEqual(a.predict('threshold',{'alternative':0,'base':5},2),0)
    def test_promotion_requires_future_evidence_and_rollback(self):
        data=rows('xp',12); frozen=START+timedelta(days=80); m=a.evaluate('xp',data,frozen); self.assertTrue(m['validation_pass']); s=a.update_registry('xp',m,data,None,frozen); self.assertEqual(s['status'],'SHADOW_VALIDATION'); self.assertEqual(s['champion'],0)
        s=a.update_registry('xp',m,data,s,frozen); self.assertEqual(s['prospective_gws'],0)
        full=rows('xp',16); promoted=START+timedelta(days=110); s=a.update_registry('xp',m,full,s,promoted); self.assertEqual(s['status'],'RESEARCH_PROMOTED'); self.assertEqual(s['champion'],.5)
        bad=[dict(r,target=0.) for r in rows('xp',20) if r['gw']>=17]; s=a.update_registry('xp',m,full+bad,s,self.end); self.assertEqual(s['status'],'ROLLED_BACK'); self.assertEqual(s['champion'],0)
    def test_promotion_rejection(self):
        data=rows('xp',12); frozen=START+timedelta(days=80); m=a.evaluate('xp',data,frozen); s=a.update_registry('xp',m,data,None,frozen); bad=[dict(r,target=0.) for r in rows('xp',16) if r['gw']>=13]; s=a.update_registry('xp',m,data+bad,s,self.end); self.assertEqual(s['status'],'REJECTED')
    def test_report_no_production_activation(self):
        with TemporaryDirectory() as d:
            with patch.object(a,'collect',return_value=({k:rows(k,1) for k in a.SPECS},[])):
                r=a.train(Path(d),asof=self.end); self.assertEqual(r['mode'],'SHADOW_ONLY'); self.assertEqual(r['production'],'V8.7.1 unchanged'); self.assertTrue((Path(d)/'report.json').is_file()); self.assertRaises(ValueError,a.train,Path(d),asof=START)
    def test_source_baseline_unchanged(self):
        self.assertNotIn('adaptive_v88', (a.ROOT/'fpl_engine.py').read_text(encoding='utf-8'))
if __name__=='__main__': unittest.main()
