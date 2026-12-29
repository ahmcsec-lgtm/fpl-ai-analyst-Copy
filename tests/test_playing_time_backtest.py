import unittest

from playing_time_backtest_v1 import score_predictions, build_report


def row(actual, p_out, p_cameo, p_start, expected=45, actual_minutes=45):
    return {
        "season": "2024-25", "gw": 10, "position": 3,
        "actual_class": actual, "actual_minutes": actual_minutes,
        "expected_minutes": expected, "p_out": p_out,
        "p_cameo": p_cameo, "p_start": p_start,
    }


class PlayingTimeBacktestTests(unittest.TestCase):
    def test_perfect_class_probabilities_have_zero_brier_and_log_loss_near_zero(self):
        result = score_predictions([
            row("out", 1, 0, 0, 0, 0),
            row("cameo", 0, 1, 0, 20, 20),
            row("start", 0, 0, 1, 90, 90),
        ])
        self.assertEqual(result["n"], 3)
        self.assertEqual(result["brier"], 0)
        self.assertAlmostEqual(result["log_loss"], 0, places=5)
        self.assertEqual(result["accuracy"], 1)

    def test_probability_normalization_handles_rounding(self):
        result = score_predictions([row("start", .20001, .29999, .50001)])
        self.assertEqual(result["n"], 1)
        self.assertGreaterEqual(result["brier"], 0)
        self.assertLessEqual(result["brier"], 2)

    def test_minutes_error_and_bias_are_reported(self):
        result = score_predictions([
            row("start", 0, 0, 1, 80, 90),
            row("out", 1, 0, 0, 10, 0),
        ])
        self.assertEqual(result["minutes_mae"], 10)
        self.assertEqual(result["minutes_bias"], 0)
        self.assertEqual(result["minutes_rmse"], 10)

    def test_empty_input_is_explicit_not_zero_accuracy(self):
        result = score_predictions([])
        self.assertEqual(result["n"], 0)
        self.assertIsNone(result["brier"])
        self.assertIsNone(result["minutes_mae"])

    def test_report_discloses_unadjusted_availability(self):
        report = build_report([row("start", 0, 0, 1)], [], [])
        self.assertFalse(report["availability_adjusted"])
        self.assertFalse(report["production_parameters_changed"])
        self.assertIn("starts > 0", report["actual_start_definition"])


    def test_holdout_calibration_uses_earlier_season_and_normalizes(self):
        from playing_time_backtest_v1 import calibrate_holdout
        rows = []
        for season in ("2023-24", "2024-25"):
            for index in range(60):
                actual = ("out", "cameo", "start")[index % 3]
                probs = {
                    "out": (0.70, 0.20, 0.10),
                    "cameo": (0.20, 0.60, 0.20),
                    "start": (0.10, 0.20, 0.70),
                }[actual]
                rows.append({
                    "season": season, "gw": index + 1, "position": index % 4 + 1,
                    "actual_class": actual, "actual_minutes": 0 if actual == "out" else 20 if actual == "cameo" else 90,
                    "expected_minutes": 30, "p_out": probs[0], "p_cameo": probs[1], "p_start": probs[2],
                })
        result = calibrate_holdout(rows)
        self.assertEqual(result["training_seasons"], ["2023-24"])
        self.assertEqual(result["holdout_season"], "2024-25")
        self.assertFalse(result["production_parameters_changed"])
        self.assertEqual(result["raw"]["n"], 60)
        self.assertEqual(result["calibrated"]["n"], 60)
        self.assertGreaterEqual(result["calibrated"]["brier"], 0)
        self.assertLessEqual(result["calibrated"]["brier"], 2)


    def test_recently_active_cohort_is_explicitly_defined_and_empty_safe(self):
        report = build_report([row("start", 0, 0, 1)], [], [])
        cohort = report["recently_active_cohort"]
        self.assertEqual(cohort["n"], 0)
        self.assertEqual(cohort["overall"]["n"], 0)
        self.assertIsNone(cohort["holdout_calibration"])
        self.assertIn("not an injury-status label", cohort["definition"])


    def test_calibration_features_include_recent_participation_context(self):
        from playing_time_backtest_v1 import _calibration_features
        sample = row("start", .1, .2, .7)
        sample.update({"recent_matches": 5, "recent_played": 4})
        features = _calibration_features([sample])[0]
        self.assertEqual(len(features), 9)
        self.assertAlmostEqual(features[-2], .8)
        self.assertAlmostEqual(features[-1], 1.0)


    def test_points_counterfactual_scores_scenario_appearance_points(self):
        from playing_time_backtest_v1 import _points_metrics
        sample = {
            "p_out": 0.0, "p_cameo": 1.0, "p_start": 0.0,
            "minutes_out": 0.0, "minutes_cameo": 20.0, "minutes_start": 90.0,
            "prior_nonappearance_ppm": 0.05, "actual_points": 2.0,
        }
        result = _points_metrics([sample])
        self.assertEqual(result["n"], 1)
        self.assertAlmostEqual(result["mae"], 0.0)

    def test_points_counterfactual_missing_historical_fields_is_explicit(self):
        from playing_time_backtest_v1 import _points_metrics
        result = _points_metrics([row("start", 0, 0, 1)])
        self.assertEqual(result["n"], 0)
        self.assertIsNone(result["mae"])

    def test_points_counterfactual_ignores_non_finite_historical_targets(self):
        from playing_time_backtest_v1 import _points_metrics
        sample = {
            "p_out": 0.0, "p_cameo": 0.0, "p_start": 1.0,
            "minutes_out": 0.0, "minutes_cameo": 20.0, "minutes_start": 90.0,
            "prior_nonappearance_ppm": 0.05, "actual_points": float("nan"),
        }
        result = _points_metrics([sample])
        self.assertEqual(result["n"], 0)
        self.assertIsNone(result["mae"])


if __name__ == "__main__":
    unittest.main()