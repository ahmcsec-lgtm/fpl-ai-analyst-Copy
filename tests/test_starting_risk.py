"""Regression tests for transparent starting-risk projections."""
import unittest

import fpl_engine as engine


class StartingRiskProfileTests(unittest.TestCase):
    def setUp(self):
        engine.configure_availability_context(
            [{"id": 18, "finished": False, "deadline_time": "2026-12-30T11:00:00Z"}],
            next_gw=18,
        )
        engine._MODEL["games"] = {1: 12}
        engine._MODEL["cache"] = {}

    def player(self, **overrides):
        player = {
            "id": 999, "team": 1, "element_type": 4, "now_cost": 75,
            "status": "d", "chance_of_playing_next_round": 75,
            "minutes": 850, "starts": 10, "appearances": 12,
            "expected_goals": 6.0, "expected_assists": 1.0,
        }
        player.update(overrides)
        return player

    def test_doubtful_player_remains_in_positive_minutes_mixture(self):
        player = self.player()
        mix = engine.playing_time_scenarios(player, 18)
        profile = engine.starting_risk_profile(player, 18, mix, 1)
        self.assertGreater(mix["start"], 0)
        self.assertGreater(mix["mean_minutes"], 0)
        self.assertEqual(profile["fpl_status"], "d")
        self.assertIn(profile["starting_risk"], {"Low", "Medium", "High"})
        self.assertIn("remains eligible", profile["risk_explanation"])

    def test_player_prediction_exposes_minutes_and_risk_fields(self):
        player = self.player()
        fixtures = {(18, 1): [{"opponent": 2, "home": True, "difficulty": 2}]}
        prediction = engine.player_prediction(player, 18, fixtures)
        self.assertGreater(prediction["xp"], 0)
        self.assertGreater(prediction["expected_minutes"], 0)
        self.assertIn(prediction["starting_risk"], {"Low", "Medium", "High"})
        self.assertGreaterEqual(prediction["start_probability_proxy"], 0)
        self.assertLessEqual(prediction["start_probability_proxy"], 1)

    def test_scenario_probabilities_sum_to_one(self):
        mix = engine.playing_time_scenarios(self.player(), 18)
        self.assertAlmostEqual(mix["out"] + mix["cameo"] + mix["start"], 1.0, places=4)

    def test_zero_chance_injury_is_not_mislabelled_as_safe(self):
        player = self.player(status="i", chance_of_playing_next_round=0)
        mix = engine.playing_time_scenarios(player, 18)
        profile = engine.starting_risk_profile(player, 18, mix, 1)
        self.assertEqual(mix["start"], 0)
        self.assertEqual(profile["starting_risk"], "High")
        self.assertEqual(profile["expected_minutes"], 0)

    def test_no_fixture_is_unknown_not_a_starting_prediction(self):
        profile = engine.starting_risk_profile(self.player(), 18, fixture_count=0)
        self.assertEqual(profile["starting_risk"], "Unknown")


if __name__ == "__main__":
    unittest.main()
