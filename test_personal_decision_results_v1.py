import copy
import unittest

from personal_decision_results_v1 import score_lineup, evaluate_snapshot, compare_results, official_manager_event, official_manager_lineup, compare_to_official_manager, finalized_gameweeks, official_transfers_by_gw, compare_transfer_decisions, aggregate_decision_performance, aggregate_transfer_outcomes, aggregate_horizon_outcomes, _free_transfers_after
from personal_decisions_v1 import build_snapshot


class PersonalDecisionResultsTests(unittest.TestCase):
    def setUp(self):
        positions = [1, 1] + [2] * 5 + [3] * 5 + [4] * 3
        self.players = [
            {"id": pid, "web_name": f"P{pid}", "element_type": pos,
             "team": (pid % 20) + 1, "now_cost": 50}
            for pid, pos in enumerate(positions, 1)
        ]
        self.market = {
            str(p["id"]): {"id": p["id"], "name": p["web_name"],
                           "position": p["element_type"], "club": p["team"],
                           "now_cost": 50}
            for p in self.players
        }
        self.row = {"gw": 18, "xi": [1, 3, 4, 5, 8, 9, 10, 11, 13, 14, 15],
                    "bench": [2, 6, 7, 12], "captain": 8, "vice": 9, "hits": 4, "chip": None,
                    "moves": [], "projected_net_xp": 55.5}
        self.live = {"elements": [
            {"id": pid, "stats": {"total_points": pid, "minutes": 90}}
            for pid in range(1, 16)
        ]}

    def test_scores_xi_captain_and_hits(self):
        result = score_lineup(self.row, self.market, self.live)
        self.assertEqual(result["active_xi_points"], sum([1, 3, 4, 5, 8, 9, 10, 11, 13, 14, 15]))
        self.assertEqual(result["captain_extra"], 8)
        self.assertEqual(result["net_points"], sum([1, 3, 4, 5, 8, 9, 10, 11, 13, 14, 15]) + 8 - 4)

    def test_lineup_diagnostics_report_hindsight_legal_xi_and_unused_bench(self):
        result = score_lineup(self.row, self.market, self.live)
        self.assertGreaterEqual(result["best_legal_xi_points"], result["starting_xi_base_points"])
        self.assertEqual(result["lineup_selection_regret"],
                         result["best_legal_xi_points"] - result["starting_xi_base_points"])
        self.assertEqual(result["autosub_gain"], 0)
        self.assertEqual(result["bench_points_left"], sum([2, 6, 7, 12]))

    def test_autosub_gain_is_separated_from_starting_xi_selection_regret(self):
        live = copy.deepcopy(self.live)
        live["elements"][2]["stats"]["minutes"] = 0
        live["elements"][2]["stats"]["total_points"] = 0
        live["elements"][5]["stats"]["total_points"] = 20
        result = score_lineup(self.row, self.market, live)
        self.assertEqual(result["autosub_gain"], 20)
        self.assertEqual(result["bench_points_left"], sum([2, 7, 12]))
        self.assertEqual(result["autosubs"][0]["in"], 6)

    def test_captaincy_regret_uses_best_playing_starting_xi_player(self):
        live = copy.deepcopy(self.live)
        for pid in self.row["xi"]:
            if pid not in (8, 9, 15):
                live["elements"][pid - 1]["stats"]["total_points"] = 1
        live["elements"][7]["stats"]["total_points"] = 2
        live["elements"][8]["stats"]["total_points"] = 4
        live["elements"][14]["stats"]["total_points"] = 10
        result = score_lineup(self.row, self.market, live)
        self.assertEqual(result["best_hindsight_captain"], 15)
        self.assertEqual(result["captain_used"], 8)
        self.assertEqual(result["captaincy_regret"], 8)

    def test_triple_captain_regret_accounts_for_extra_multiplier(self):
        live = copy.deepcopy(self.live)
        for pid in self.row["xi"]:
            if pid not in (8, 15):
                live["elements"][pid - 1]["stats"]["total_points"] = 1
        live["elements"][7]["stats"]["total_points"] = 2
        live["elements"][14]["stats"]["total_points"] = 10
        result = score_lineup({**self.row, "chip": "3xc"}, self.market, live)
        self.assertEqual(result["captaincy_regret"], 16)

    def test_bench_boost_has_no_unused_bench_points(self):
        result = score_lineup({**self.row, "chip": "bboost"}, self.market, self.live)
        self.assertEqual(result["bench_points_left"], 0)

    def test_captain_falls_back_to_vice(self):
        live = copy.deepcopy(self.live)
        live["elements"][7]["stats"]["minutes"] = 0
        result = score_lineup(self.row, self.market, live)
        self.assertEqual(result["captain_used"], 9)
        self.assertEqual(result["captain_extra"], 9)

    def test_carded_zero_minute_captain_keeps_captaincy(self):
        live = copy.deepcopy(self.live)
        live["elements"][7]["stats"]["minutes"] = 0
        live["elements"][7]["stats"]["red_cards"] = 1
        live["elements"][7]["stats"]["total_points"] = -2
        result = score_lineup(self.row, self.market, live)
        self.assertEqual(result["captain_used"], 8)
        self.assertEqual(result["captain_extra"], -2)

    def test_outfield_autosub_respects_formation(self):
        live = copy.deepcopy(self.live)
        live["elements"][2]["stats"]["minutes"] = 0
        result = score_lineup(self.row, self.market, live)
        self.assertEqual(result["autosubs"][0]["in"], 6)
        self.assertEqual(result["autosubs"][0]["out"], 3)

    def test_autosubs_skip_higher_priority_player_if_formation_would_be_illegal(self):
        live = copy.deepcopy(self.live)
        live["elements"][2]["stats"]["minutes"] = 0
        live["elements"][2]["stats"]["total_points"] = 0
        row = {**self.row, "bench": [2, 12, 6, 7]}
        result = score_lineup(row, self.market, live)
        self.assertEqual(result["autosubs"][0]["in"], 6)
        self.assertEqual(result["autosubs"][0]["out"], 3)

    def test_autosubs_skip_bench_player_who_did_not_play(self):
        live = copy.deepcopy(self.live)
        live["elements"][2]["stats"]["minutes"] = 0
        live["elements"][2]["stats"]["total_points"] = 0
        live["elements"][5]["stats"]["minutes"] = 0
        live["elements"][5]["stats"]["total_points"] = 0
        result = score_lineup(self.row, self.market, live)
        self.assertEqual(result["autosubs"][0]["in"], 7)
        self.assertEqual(result["autosubs"][0]["out"], 3)

    def test_goalkeeper_autosub_uses_bench_goalkeeper(self):
        live = copy.deepcopy(self.live)
        live["elements"][0]["stats"]["minutes"] = 0
        live["elements"][0]["stats"]["total_points"] = 0
        result = score_lineup(self.row, self.market, live)
        self.assertEqual(result["autosubs"][0], {"out": 1, "in": 2, "type": "goalkeeper"})
        self.assertEqual(result["active_xi_points"], sum([2, 3, 4, 5, 8, 9, 10, 11, 13, 14, 15]))

    def test_carded_zero_minute_substitute_counts_as_played(self):
        live = copy.deepcopy(self.live)
        live["elements"][5]["stats"]["minutes"] = 0
        live["elements"][5]["stats"]["yellow_cards"] = 1
        live["elements"][5]["stats"]["total_points"] = 1
        live["elements"][2]["stats"]["minutes"] = 0
        live["elements"][2]["stats"]["total_points"] = 0
        result = score_lineup(self.row, self.market, live)
        self.assertEqual(result["autosubs"][0]["in"], 6)
        self.assertEqual(result["played_starters"], 10)

    def test_triple_captain_adds_two_extra_copies_of_captain_points(self):
        result = score_lineup({**self.row, "chip": "3xc"}, self.market, self.live)
        self.assertEqual(result["captain_extra"], 16)
        self.assertEqual(result["net_points"], result["gross_points"] - 4)

    def test_bench_boost_counts_all_bench_points(self):
        result = score_lineup({**self.row, "chip": "bboost"}, self.market, self.live)
        self.assertEqual(result["bench_boost_points"], sum([2, 6, 7, 12]))

    def test_bench_boost_does_not_double_count_autosubbed_player(self):
        live = copy.deepcopy(self.live)
        live["elements"][2]["stats"]["minutes"] = 0
        live["elements"][2]["stats"]["total_points"] = 0
        row = {**self.row, "chip": "bboost"}
        result = score_lineup(row, self.market, live)
        expected_original_xi = sum(pid for pid in row["xi"] if pid != 3)
        expected_bench = sum(row["bench"])
        self.assertEqual(result["active_xi_points"], expected_original_xi)
        self.assertEqual(result["bench_boost_points"], expected_bench)
        self.assertEqual(result["gross_points"], expected_original_xi + expected_bench + 8)
        self.assertEqual(result["autosubs"], [])

    def test_only_fully_finalized_gameweeks_are_scored(self):
        events = [
            {"id": 18, "finished": True, "data_checked": True},
            {"id": 19, "finished": True, "data_checked": False},
            {"id": 20, "finished": False, "data_checked": True},
        ]
        self.assertEqual(finalized_gameweeks(events, {18, 19, 20, 21}), {18})

    def test_evaluation_ignores_unfinished_gameweeks(self):
        no_transfer_row = {**self.row, "hits": 0}
        advice = {
            "decision_audit": {"paths": {"auto":[no_transfer_row], "best_roll":[no_transfer_row],
                "no_transfers":[no_transfer_row]}, "risk_pairs":[], "risk_status":"inactive"},
            "action":"ROLL", "recommended_option":"ROLL", "first_moves":[],
            "planned_net_xp":55.5, "roll_first_net_xp":55.5,
            "transfer_first_net_xp":54.0, "decision_margin":0.0,
            "monte_carlo":{"status":"inactive"}, "decision_version":"8.5",
        }
        snapshot = build_snapshot(team_id=1645144, season="2026-27", gw=18,
            deadline_utc="2026-12-30T18:00:00Z", squad=self.players, bank=4,
            free_transfers=4, strategy="Auto AI", horizon=3, allow_hits=True,
            max_transfers=3, advice=advice, players=self.players,
            captured_utc="2026-12-29T00:00:00Z")
        self.assertEqual(evaluate_snapshot(snapshot, {18:self.live}, set()), [])

    def test_official_manager_event_is_reported_without_recalculation(self):
        result = official_manager_event({"entry_history": {
            "points": 62, "event_transfers_cost": 4,
            "event_transfers": 2, "points_on_bench": 8}, "active_chip": "bboost"})
        self.assertEqual(result["official_manager_event_points"], 62)
        self.assertEqual(result["official_manager_net_points"], 58)
        self.assertEqual(result["official_transfer_hit_cost"], 4)
        self.assertEqual(result["official_transfers"], 2)
        self.assertEqual(result["official_chip"], "bboost")

    def test_official_manager_lineup_extracts_real_xi_bench_and_captains(self):
        picks = {
            "entry_history": {"event": 18, "event_transfers_cost": 4},
            "active_chip": "bboost",
            "picks": [
                {"element": pid, "position": pos,
                 "is_captain": pid == 8, "is_vice_captain": pid == 9}
                for pos, pid in enumerate(self.row["xi"] + self.row["bench"], 1)
            ],
        }
        lineup = official_manager_lineup(picks)
        self.assertEqual(lineup["gw"], 18)
        self.assertEqual(lineup["xi"], self.row["xi"])
        self.assertEqual(lineup["bench"], self.row["bench"])
        self.assertEqual(lineup["captain"], 8)
        self.assertEqual(lineup["vice"], 9)
        self.assertEqual(lineup["hits"], 4)
        self.assertEqual(lineup["chip"], "bboost")

    def test_official_manager_lineup_rejects_invalid_positions(self):
        picks = {
            "entry_history": {"event": 18, "event_transfers_cost": 0},
            "picks": [
                {"element": pid, "position": pos,
                 "is_captain": pid == 8, "is_vice_captain": pid == 9}
                for pos, pid in enumerate(self.row["xi"] + self.row["bench"], 1)
            ],
        }
        picks["picks"][0]["position"] = 2
        with self.assertRaises(ValueError):
            official_manager_lineup(picks)

    def test_ai_comparison_reconciles_actual_manager_lineup_score(self):
        manager_lineup = score_lineup(self.row, self.market, self.live)
        manager = {18: {
            "official_manager_event_points": manager_lineup["net_points"] + 4,
            "official_transfer_hit_cost": 4,
            "lineup_score": manager_lineup,
        }}
        result = compare_to_official_manager(
            [{"gw": 18, "recommended_net_points": manager_lineup["net_points"] + 3}],
            manager,
        )[0]
        self.assertEqual(result["official_manager_lineup_net_points"], manager_lineup["net_points"])
        self.assertEqual(result["recommended_minus_official_lineup"], 3)
        self.assertEqual(result["official_lineup_score_delta"], 0)

    def test_official_transfer_history_is_grouped_by_gameweek(self):
        grouped = official_transfers_by_gw([
            {"event": 18, "element_in": 21, "element_out": 4, "time": "2026-12-01T10:00:00Z"},
            {"event": 19, "element_in": 22, "element_out": 5, "time": "2026-12-08T10:00:00Z"},
            {"event": 18, "element_in": 23, "element_out": 6, "time": "2026-12-02T10:00:00Z"},
        ])
        self.assertEqual([(m["out"], m["in"]) for m in grouped[18]],
                         [(4, 21), (6, 23)])
        self.assertEqual(grouped[19][0]["out"], 5)

    def test_official_transfer_history_rejects_invalid_rows(self):
        with self.assertRaises(ValueError):
            official_transfers_by_gw([{"event": 18, "element_in": 4}])

    def test_transfer_audit_detects_roll_decision_mismatch(self):
        no_transfer_row = {**self.row, "hits": 0}
        advice = {
            "decision_audit": {"paths": {"auto": [no_transfer_row],
                "best_roll": [no_transfer_row], "no_transfers": [no_transfer_row]},
                "risk_pairs": [], "risk_status": "inactive"},
            "action": "ROLL", "recommended_option": "ROLL", "first_moves": [],
            "planned_net_xp": 55.5, "roll_first_net_xp": 55.5,
            "transfer_first_net_xp": 54.0, "decision_margin": 0.0,
            "monte_carlo": {"status": "inactive"}, "decision_version": "8.5",
        }
        snapshot = build_snapshot(team_id=1645144, season="2026-27", gw=18,
            deadline_utc="2026-12-30T18:00:00Z", squad=self.players, bank=4,
            free_transfers=4, strategy="Auto AI", horizon=1, allow_hits=True,
            max_transfers=3, advice=advice, players=self.players,
            captured_utc="2026-12-29T00:00:00Z")
        grouped = {18: [{"out": 3, "in": 16}]}
        result = compare_transfer_decisions(snapshot, grouped, {18: {
            "official_transfer_hit_cost": 0, "official_chip": None}})[0]
        self.assertTrue(result["ai_roll_recommended"])
        self.assertFalse(result["manager_rolled"])
        self.assertFalse(result["roll_decision_match"])
        self.assertFalse(result["exact_transfer_match"])
        self.assertEqual(result["official_transfer_count"], 1)

    def test_transfer_audit_keeps_missing_official_history_missing(self):
        no_transfer_row = {**self.row, "hits": 0}
        advice = {
            "decision_audit": {"paths": {"auto": [no_transfer_row],
                "best_roll": [no_transfer_row], "no_transfers": [no_transfer_row]},
                "risk_pairs": [], "risk_status": "inactive"},
            "action": "ROLL", "recommended_option": "ROLL", "first_moves": [],
            "monte_carlo": {"status": "inactive"}, "decision_version": "8.5",
        }
        snapshot = build_snapshot(team_id=1645144, season="2026-27", gw=18,
            deadline_utc="2026-12-30T18:00:00Z", squad=self.players, bank=4,
            free_transfers=4, strategy="Auto AI", horizon=1, allow_hits=True,
            max_transfers=3, advice=advice, players=self.players,
            captured_utc="2026-12-29T00:00:00Z")
        self.assertEqual(compare_transfer_decisions(snapshot, {}), [])


    def test_aggregate_performance_sums_only_available_counterfactuals(self):
        rows = [
            {"Snapshot": "GW18", "AI recommended net points": 60,
             "Roll-first net points": 58, "AI minus roll-first": 2,
             "No-transfer net points": 55, "AI minus no-transfer": 5,
             "Official net points (after hits)": 57, "AI minus official net": 3},
            {"Snapshot": "GW18", "AI recommended net points": 50,
             "Roll-first net points": None, "AI minus roll-first": None,
             "No-transfer net points": 49, "AI minus no-transfer": 1,
             "Official net points (after hits)": None, "AI minus official net": None},
            {"Snapshot": "GW19", "AI recommended net points": 42,
             "Roll-first net points": 40, "AI minus roll-first": 2,
             "No-transfer net points": None, "AI minus no-transfer": None,
             "Official net points (after hits)": 41, "AI minus official net": 1},
        ]
        result = aggregate_decision_performance(rows)
        self.assertEqual(result[0]["Snapshot"], "GW18")
        self.assertEqual(result[0]["Completed GWs"], 2)
        self.assertEqual(result[0]["AI net points"], 110)
        self.assertEqual(result[0]["AI vs roll-first"], 2)
        self.assertEqual(result[0]["AI vs no-transfer"], 6)
        self.assertEqual(result[0]["AI vs official manager"], 3)
        self.assertEqual(result[1]["AI vs no-transfer"], None)

    def test_transfer_outcomes_are_grouped_by_ai_decision_and_keep_missing_values(self):
        rows = [
            {"Snapshot": "GW18", "AI planned transfers": 1, "AI planned hit cost": 0,
             "Official chip": None, "AI recommended net points": 60,
             "Roll-first net points": 58, "No-transfer net points": 55},
            {"Snapshot": "GW18", "AI planned transfers": 2, "AI planned hit cost": 4,
             "Official chip": None, "AI recommended net points": 48,
             "Roll-first net points": 52, "No-transfer net points": 51},
            {"Snapshot": "GW18", "AI planned transfers": 0, "AI planned hit cost": 0,
             "Official chip": None, "AI recommended net points": 57,
             "Roll-first net points": None, "No-transfer net points": 56},
            {"Snapshot": "GW18", "AI planned transfers": 0, "AI planned hit cost": 0,
             "Official chip": "bboost", "AI recommended net points": 70,
             "Roll-first net points": 65, "No-transfer net points": 62},
        ]
        result = aggregate_transfer_outcomes(rows)
        by_cohort = {row["AI decision cohort"]: row for row in result}
        self.assertEqual(by_cohort["AI transferred (no hit)"]["AI vs roll-first"], 2)
        self.assertEqual(by_cohort["AI hit"]["AI vs roll-first"], -4)
        self.assertIsNone(by_cohort["AI rolled"]["AI vs roll-first"])
        self.assertEqual(by_cohort["Chip: bboost"]["AI vs no-transfer"], 8)

    def test_free_transfer_carry_rule_respects_wildcard_and_free_hit(self):
        self.assertEqual(_free_transfers_after(2, 3, "wildcard"), 3)
        self.assertEqual(_free_transfers_after(2, 3, "freehit"), 3)
        self.assertEqual(_free_transfers_after(4, 2, None), 3)
        self.assertEqual(_free_transfers_after(5, 0, None), 5)
        self.assertEqual(_free_transfers_after(1, 3, None), 1)

    def test_horizon_outcomes_track_realized_points_hits_and_free_transfer_flexibility(self):
        rows = [
            {"Snapshot": "GW18", "Path": "auto", "GW": 18, "Actual net points": 60,
             "Projected net xP": 55, "Transfers": 1, "Hits": 0,
             "FT before": 2, "FT after": 2},
            {"Snapshot": "GW18", "Path": "auto", "GW": 19, "Actual net points": 48,
             "Projected net xP": 52, "Transfers": 2, "Hits": 4,
             "FT before": 2, "FT after": 1},
            {"Snapshot": "GW18", "Path": "best_roll", "GW": 18, "Actual net points": 58,
             "Projected net xP": 54, "Transfers": 0, "Hits": 0,
             "FT before": 2, "FT after": 3},
        ]
        result = aggregate_horizon_outcomes(rows)
        ai = next(row for row in result if row["Plan path"] == "AI recommended")
        roll = next(row for row in result if row["Plan path"] == "Roll-first")
        self.assertEqual(ai["Completed GWs"], 2)
        self.assertEqual(ai["Actual net points"], 108)
        self.assertEqual(ai["Transfers made"], 3)
        self.assertEqual(ai["Hit points paid"], 4)
        self.assertEqual(ai["FT at end"], 1)
        self.assertEqual(roll["FT at end"], 3)

    def test_missing_comparison_is_not_filled_with_zero(self):
        results = [{"path":"auto","gw":18,"net_points":60,"projected_net_xp":55}]
        comparison = compare_results(results)
        self.assertIsNone(comparison[0]["recommended_minus_roll"])
        self.assertIsNone(comparison[0]["recommended_minus_no_transfer"])

    def test_recommended_plan_is_compared_with_official_manager_points(self):
        rows = [{"gw":18,"recommended_net_points":61,"roll_net_points":58}]
        manager = {18: {"official_manager_event_points": 55,
            "official_transfer_hit_cost": 4, "official_transfers": 2,
            "official_points_on_bench": 8, "official_chip": "bboost"}}
        result = compare_to_official_manager(rows, manager)
        self.assertEqual(result[0]["official_manager_event_points"], 55)
        self.assertEqual(result[0]["official_manager_net_points"], 51)
        self.assertEqual(result[0]["recommended_minus_official_manager"], 10)
        self.assertEqual(result[0]["official_transfer_hit_cost"], 4)
        self.assertEqual(result[0]["official_transfers"], 2)
        self.assertEqual(result[0]["official_points_on_bench"], 8)
        self.assertEqual(result[0]["official_chip"], "bboost")
        self.assertIsNone(result[0]["official_manager_lineup_net_points"])

    def test_missing_official_manager_event_remains_blank(self):
        rows = [{"gw":19,"recommended_net_points":61}]
        result = compare_to_official_manager(rows, {})
        self.assertIsNone(result[0]["official_manager_event_points"])
        self.assertIsNone(result[0]["official_manager_net_points"])
        self.assertIsNone(result[0]["recommended_minus_official_manager"])


if __name__ == "__main__":
    unittest.main()
