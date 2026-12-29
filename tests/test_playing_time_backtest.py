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


if __name__ == "__main__":
    unittest.main()
