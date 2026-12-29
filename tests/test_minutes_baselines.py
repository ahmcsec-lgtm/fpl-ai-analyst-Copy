import unittest
from ml_v81 import minutes_baselines


class MinutesBaselineTests(unittest.TestCase):
    def test_season_prior_is_shrunk_and_recent_form_is_bounded(self):
        history = [{"minutes": 90, "fixture": 1} for _ in range(10)]
        season, blended = minutes_baselines(history)
        self.assertGreater(season, 0)
        self.assertLessEqual(blended, 90)
        self.assertAlmostEqual(season, 82.0, places=1)

    def test_one_recent_absence_does_not_trigger_persistent_absence_penalty(self):
        history = [{"minutes": 90, "fixture": 1} for _ in range(8)]
        history[-1] = {"minutes": 0, "fixture": 1}
        season, blended = minutes_baselines(history)
        self.assertGreater(blended, 60)
        self.assertGreaterEqual(blended, season * .60)

    def test_persistent_recent_absences_reduce_recent_blend(self):
        history = [{"minutes": 90, "fixture": 1} for _ in range(8)]
        history[-3:] = [{"minutes": 0, "fixture": 1} for _ in range(3)]
        season, blended = minutes_baselines(history)
        self.assertLess(blended, season)

    def test_double_gameweek_counts_two_fixtures(self):
        history = [{"minutes": 90, "fixture": 2}] + [
            {"minutes": 45, "fixture": 1} for _ in range(4)
        ]
        season, blended = minutes_baselines(history)
        self.assertGreaterEqual(season, 0)
        self.assertLessEqual(blended, 90)


if __name__ == "__main__":
    unittest.main()
