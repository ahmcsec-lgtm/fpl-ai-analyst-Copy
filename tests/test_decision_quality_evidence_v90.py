import unittest

from decision_quality_evidence_v90 import MIN_DECISIONS, audit_group, build_report, wilson_interval


class DecisionEvidenceV90Tests(unittest.TestCase):
    def test_wilson_interval_is_bounded_and_wider_for_small_samples(self):
        small = wilson_interval(3, 3)
        large = wilson_interval(30, 30)
        self.assertLessEqual(small[0], 1.0)
        self.assertEqual(small[1], 1.0)
        self.assertGreater(small[1] - small[0], large[1] - large[0])

    def test_small_transfer_and_captain_samples_are_exploratory(self):
        result = audit_group({
            "captured": 7, "evaluated": 6, "pending": 1,
            "transfer": {"n": 6, "correct_rate": 5 / 6, "roll_n": 0, "transfer_n": 6},
            "captain": {"n": 6, "average_regret": 4.3, "average_bonus": 7},
            "strategies": [{"strategy": "Auto", "reference": "Roll", "n": 6, "avg_gain": 2, "win_rate": .8}],
            "chip_counterfactuals": [],
        })
        self.assertEqual(result["transfer"]["evidence_status"], "EXPLORATORY")
        self.assertEqual(result["captain"]["evidence_status"], "EXPLORATORY")
        self.assertEqual(result["strategies"][0]["evidence_status"], "EXPLORATORY")
        self.assertFalse(result["promotion_eligible"])

    def test_minimum_sample_threshold_is_explicit(self):
        result = audit_group({
            "transfer": {"n": MIN_DECISIONS, "correct_rate": .6},
            "captain": {"n": MIN_DECISIONS},
        })
        self.assertEqual(result["transfer"]["evidence_status"], "MINIMUM_SAMPLE_MET")
        self.assertEqual(result["captain"]["evidence_status"], "MINIMUM_SAMPLE_MET")
        self.assertFalse(result["promotion_eligible"])

    def test_live_and_replay_are_not_pooled(self):
        report = build_report({"seasons": {"2026-27": {
            "live": {"captured": 3, "evaluated": 3, "transfer": {"n": 3}},
            "replay": {"captured": 6, "evaluated": 6, "transfer": {"n": 6}},
        }}})
        self.assertFalse(report["live_and_replay_pooled"])
        self.assertEqual(report["seasons"]["2026-27"]["live"]["transfer"]["n"], 3)
        self.assertEqual(report["seasons"]["2026-27"]["replay"]["transfer"]["n"], 6)
        self.assertFalse(report["production_parameters_changed"])


if __name__ == "__main__":
    unittest.main()
