import copy
import unittest

from personal_decisions_v1 import build_snapshot, validate_snapshot


class PersonalDecisionSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.players = [
            {"id": i, "web_name": f"P{i}", "element_type": 1 if i <= 2 else (2 if i <= 7 else (3 if i <= 12 else 4)),
             "team": (i % 20) + 1, "now_cost": 50}
            for i in range(1, 16)
        ]
        # A valid 4-4-2 starting XI plus four substitutes.
        self.row = {"gw": 18, "xi": list(range(1, 12)), "bench": [12, 13, 14, 15],
                    "captain": 1, "vice": 2, "hits": 0, "chip": None,
                    "moves": [], "projected_net_xp": 55.5}
        self.advice = {
            "decision_audit": {"paths": {
                "auto": [self.row], "best_roll": [self.row], "no_transfers": [self.row]},
                "risk_pairs": [], "risk_status": "inactive"},
            "action": "ROLL", "recommended_option": "ROLL", "first_moves": [],
            "planned_net_xp": 55.5, "roll_first_net_xp": 55.5,
            "transfer_first_net_xp": 54.0, "decision_margin": 0.0,
            "monte_carlo": {"status": "inactive"}, "decision_version": "8.5",
        }

    def build(self):
        return build_snapshot(team_id=1645144, season="2026-27", gw=18,
            deadline_utc="2026-12-30T18:00:00Z", squad=self.players, bank=4,
            free_transfers=4, strategy="Auto AI", horizon=3, allow_hits=True,
            max_transfers=3, advice=self.advice, players=self.players,
            captured_utc="2026-12-29T00:00:00Z")

    def test_snapshot_is_valid_and_hashes_personal_decision(self):
        snapshot = self.build()
        self.assertEqual(validate_snapshot(snapshot)["team_id"], 1645144)
        self.assertEqual(snapshot["paths"]["auto"][0]["captain"], 1)

    def test_modified_snapshot_is_rejected(self):
        snapshot = self.build()
        snapshot["settings"]["free_transfers"] = 1
        with self.assertRaisesRegex(ValueError, "integrity"):
            validate_snapshot(snapshot)

    def test_snapshot_after_deadline_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "deadline has passed"):
            build_snapshot(team_id=1645144, season="2026-27", gw=18,
                deadline_utc="2026-12-29T00:00:00Z", squad=self.players, bank=4,
                free_transfers=4, strategy="Auto AI", horizon=3, allow_hits=True,
                max_transfers=3, advice=self.advice, players=self.players,
                captured_utc="2026-12-29T00:00:01Z")

    def test_future_lineup_must_match_recorded_transfer(self):
        advice = copy.deepcopy(self.advice)
        next_row = copy.deepcopy(self.row)
        next_row["gw"] = 19
        next_row["moves"] = [{"out": 1, "in": 16}]
        advice["decision_audit"]["paths"] = {
            "auto": [self.row, next_row],
            "best_roll": [self.row, next_row],
            "no_transfers": [self.row, {**self.row, "gw": 19}],
        }
        with self.assertRaisesRegex(ValueError, "lineup does not match"):
            build_snapshot(team_id=1645144, season="2026-27", gw=18,
                deadline_utc="2026-12-30T18:00:00Z", squad=self.players, bank=4,
                free_transfers=4, strategy="Auto AI", horizon=2, allow_hits=True,
                max_transfers=3, advice=advice, players=self.players)

    def test_future_lineup_accepts_transfer_and_updated_squad(self):
        advice = copy.deepcopy(self.advice)
        market = self.players + [
            {"id": 16, "web_name": "P16", "element_type": 1, "team": 17, "now_cost": 50}
        ]
        next_row = copy.deepcopy(self.row)
        next_row["gw"] = 19
        next_row["xi"] = [16] + list(range(2, 12))
        next_row["captain"] = 2
        next_row["vice"] = 3
        next_row["moves"] = [{"out": 1, "in": 16}]
        advice["decision_audit"]["paths"] = {
            "auto": [self.row, next_row],
            "best_roll": [self.row, next_row],
            "no_transfers": [self.row, {**self.row, "gw": 19}],
        }
        snapshot = build_snapshot(team_id=1645144, season="2026-27", gw=18,
            deadline_utc="2026-12-30T18:00:00Z", squad=self.players, bank=4,
            free_transfers=4, strategy="Auto AI", horizon=2, allow_hits=True,
            max_transfers=3, advice=advice, players=market)
        self.assertIn("16", snapshot["players"])
        self.assertEqual(snapshot["paths"]["auto"][1]["moves"], [{"out": 1, "in": 16}])

    def test_snapshot_rejects_captain_outside_starting_xi(self):
        advice = copy.deepcopy(self.advice)
        advice["decision_audit"]["paths"]["auto"][0]["captain"] = 12
        with self.assertRaisesRegex(ValueError, "captain and vice"):
            build_snapshot(team_id=1645144, season="2026-27", gw=18,
                deadline_utc="2026-12-30T18:00:00Z", squad=self.players, bank=4,
                free_transfers=4, strategy="Auto AI", horizon=1, allow_hits=True,
                max_transfers=3, advice=advice, players=self.players)

    def test_snapshot_rejects_incorrect_per_gameweek_hit_cost(self):
        advice = copy.deepcopy(self.advice)
        row = copy.deepcopy(self.row)
        row["hits"] = 4
        row["moves"] = [{"out": 1, "in": 16}]
        advice["decision_audit"]["paths"] = {
            "auto": [row], "best_roll": [self.row], "no_transfers": [self.row]
        }
        market = self.players + [
            {"id": 16, "web_name": "P16", "element_type": 1, "team": 17, "now_cost": 50}
        ]
        row["xi"] = [16] + list(range(2, 12))
        row["captain"] = 16
        with self.assertRaisesRegex(ValueError, "hit cost does not match"):
            build_snapshot(team_id=1645144, season="2026-27", gw=18,
                deadline_utc="2026-12-30T18:00:00Z", squad=self.players, bank=4,
                free_transfers=4, strategy="Auto AI", horizon=1, allow_hits=True,
                max_transfers=3, advice=advice, players=market)

    def test_missing_comparison_path_is_rejected(self):
        advice = copy.deepcopy(self.advice)
        advice["decision_audit"]["paths"].pop("best_roll")
        with self.assertRaisesRegex(ValueError, "missing"):
            build_snapshot(team_id=1, season="2026-27", gw=18,
                deadline_utc="2026-12-30T18:00:00Z", squad=self.players, bank=4,
                free_transfers=4, strategy="Auto AI", horizon=3, allow_hits=True,
                max_transfers=3, advice=advice, players=self.players)


if __name__ == "__main__":
    unittest.main()
