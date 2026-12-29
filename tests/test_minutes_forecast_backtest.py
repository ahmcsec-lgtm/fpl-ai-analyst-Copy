"""Tests for personal minutes-forecast backtesting."""
import unittest

from personal_decisions_v1 import _canonical, validate_snapshot
from personal_decision_results_v1 import evaluate_minutes_forecasts


def snapshot_with_forecasts():
    payload = {
        "schema": 1, "kind": "personal_fpl_decision",
        "captured_utc": "2026-12-01T10:00:00+00:00",
        "deadline_utc": "2026-12-01T11:00:00+00:00",
        "season": "2026", "gw": 10, "team_id": 123,
        "settings": {"free_transfers": 1},
        "squad": [{"id": i} for i in range(1, 16)],
        "paths": {"auto": [], "best_roll": [], "no_transfers": []},
        "players": {},
        "minutes_forecasts": {"10": {"1": 80.0, "2": 45.0, "3": 0.0}},
    }
    import hashlib
    payload["snapshot_sha256"] = hashlib.sha256(_canonical(payload)).hexdigest()
    return payload


class MinutesForecastBacktestTests(unittest.TestCase):
    def test_mae_and_bias_against_official_minutes(self):
        snapshot = snapshot_with_forecasts()
        live = {"10": None}
        live_by_gw = {10: {"elements": [
            {"id": 1, "stats": {"minutes": 90}},
            {"id": 2, "stats": {"minutes": 0}},
            {"id": 3, "stats": {"minutes": 0}},
        ]}}
        rows = evaluate_minutes_forecasts(snapshot, live_by_gw, {10})
        self.assertEqual(rows[0]["sample_size"], 3)
        self.assertAlmostEqual(rows[0]["mae_minutes"], 15.0)
        self.assertAlmostEqual(rows[0]["bias_minutes"], 5.0)

    def test_unfinished_gameweek_is_not_scored(self):
        self.assertEqual(evaluate_minutes_forecasts(snapshot_with_forecasts(), {}, set()), [])

    def test_legacy_snapshot_without_minutes_forecasts_is_supported(self):
        snapshot = snapshot_with_forecasts()
        del snapshot["minutes_forecasts"]
        import hashlib
        snapshot.pop("snapshot_sha256")
        snapshot["snapshot_sha256"] = hashlib.sha256(_canonical(snapshot)).hexdigest()
        self.assertEqual(evaluate_minutes_forecasts(snapshot, {}, {10}), [])


if __name__ == "__main__":
    unittest.main()
