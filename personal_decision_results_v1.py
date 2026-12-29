"""Evaluate frozen personal FPL plans against completed official Gameweek data."""
from __future__ import annotations

from itertools import combinations

from personal_decisions_v1 import validate_snapshot


def _live_elements(live: dict) -> dict[int, dict]:
    if not isinstance(live, dict) or not isinstance(live.get("elements"), list):
        raise ValueError("FPL live Gameweek data has an unexpected format.")
    result = {}
    for item in live["elements"]:
        try:
            pid = int(item["id"])
            stats = item["stats"]
            minutes = int(stats["minutes"])
            yellow_cards = int(stats.get("yellow_cards", 0))
            red_cards = int(stats.get("red_cards", 0))
            result[pid] = {
                "points": int(stats["total_points"]), "minutes": minutes,
                "played": minutes > 0 or yellow_cards > 0 or red_cards > 0,
            }
        except (KeyError, TypeError, ValueError):
            raise ValueError("FPL live data is missing a player's points or minutes.")
    return result


def score_lineup(row: dict, players: dict, live: dict) -> dict:
    """Score a frozen XI using actual points, captaincy and FPL-style autosubs."""
    stats = _live_elements(live)
    xi = [int(x) for x in row.get("xi", [])]
    bench = [int(x) for x in row.get("bench", [])]
    ids = xi + bench
    if len(xi) != 11 or len(bench) != 4 or len(set(ids)) != 15:
        raise ValueError("Frozen lineup must contain 11 starters and 4 unique substitutes.")
    missing = set(xi + bench).difference(stats)
    if missing:
        raise ValueError("FPL live data is missing one or more players in this saved lineup.")
    missing_meta = set(xi + bench).difference(int(k) for k in players)
    if missing_meta:
        raise ValueError("Snapshot player metadata is incomplete; this lineup cannot be scored.")

    positions = {int(pid): int(players[str(pid)]["position"]) for pid in xi + bench}
    active = list(xi)
    substitutions = []
    # Bench Boost scores the original 15-player squad directly. Applying
    # autosubs as well would count an incoming substitute twice.
    if row.get("chip") != "bboost":
        absent_gk = next((pid for pid in xi if positions[pid] == 1 and not stats[pid]["played"]), None)
        bench_gk = next((pid for pid in bench if positions[pid] == 1 and stats[pid]["played"]), None)
        if absent_gk is not None and bench_gk is not None:
            active[active.index(absent_gk)] = bench_gk
            substitutions.append({"out": absent_gk, "in": bench_gk, "type": "goalkeeper"})

        def formation(ids):
            return {p: sum(1 for pid in ids if positions[pid] == p) for p in (2, 3, 4)}

        absent_outfield = [pid for pid in xi if positions[pid] != 1 and not stats[pid]["played"]]
        bench_outfield = [pid for pid in bench if positions[pid] != 1 and stats[pid]["played"]]
        # FPL processes eligible outfield substitutes in the manager's bench order.
        for candidate in bench_outfield:
            for absent in absent_outfield:
                if absent in active:
                    proposed = [candidate if pid == absent else pid for pid in active]
                    counts = formation(proposed)
                    legal = (3 <= counts[2] <= 5 and 2 <= counts[3] <= 5
                             and 1 <= counts[4] <= 3)
                    if legal:
                        active = proposed
                        substitutions.append({"out": absent, "in": candidate, "type": "outfield"})
                        break

    active_points = sum(stats[pid]["points"] for pid in active)
    starting_xi_points = sum(stats[pid]["points"] for pid in xi)
    # Hindsight upper bound: best legal formation from the frozen 15, using
    # actual points. This is a diagnostic, never an actionable forecast.
    best_legal_xi_points = None
    for candidate in combinations(ids, 11):
        counts = {position: sum(1 for pid in candidate if positions[pid] == position)
                  for position in (1, 2, 3, 4)}
        if (counts[1] == 1 and 3 <= counts[2] <= 5
                and 2 <= counts[3] <= 5 and 1 <= counts[4] <= 3):
            score = sum(stats[pid]["points"] for pid in candidate)
            if best_legal_xi_points is None or score > best_legal_xi_points:
                best_legal_xi_points = score

    captain = int(row.get("captain", 0))
    vice = int(row.get("vice", 0))
    captain_used = captain if captain in active and stats[captain]["played"] else (
        vice if vice in active and stats[vice]["played"] else None
    )
    chip = row.get("chip")
    multiplier = 3 if chip == "3xc" else 2
    captain_points = stats[captain_used]["points"] if captain_used is not None else 0
    captain_extra = captain_points * (multiplier - 1)
    eligible_captains = [pid for pid in xi if stats[pid]["played"]]
    best_captain = max(eligible_captains, key=lambda pid: stats[pid]["points"], default=None)
    best_captain_points = stats[best_captain]["points"] if best_captain is not None else 0
    captaincy_regret = max(0, best_captain_points - captain_points) * (multiplier - 1)

    bench_points = sum(stats[pid]["points"] for pid in bench) if chip == "bboost" else 0
    bench_points_left = (0 if chip == "bboost" else
                         sum(stats[pid]["points"] for pid in bench if pid not in active))
    hits = int(row.get("hits", 0))
    gross = active_points + captain_extra + bench_points
    return {
        "gross_points": gross, "active_xi_points": active_points,
        "starting_xi_base_points": starting_xi_points,
        "best_legal_xi_points": best_legal_xi_points,
        "lineup_selection_regret": max(0, best_legal_xi_points - starting_xi_points)
                                   if best_legal_xi_points is not None else None,
        "autosub_gain": active_points - starting_xi_points,
        "captain_extra": captain_extra, "captain_used": captain_used,
        "best_hindsight_captain": best_captain,
        "captaincy_regret": captaincy_regret,
        "bench_boost_points": bench_points, "bench_points_left": bench_points_left,
        "hits": hits, "net_points": gross - hits, "autosubs": substitutions,
        "played_starters": sum(1 for pid in xi if stats[pid]["played"]),
        "actual_minutes": sum(stats[pid]["minutes"] for pid in active),
    }


def finalized_gameweeks(events: list[dict], requested_gws: set[int]) -> set[int]:
    """Only score Gameweeks whose fixtures and official data are both final."""
    lookup = {int(event["id"]): event for event in events}
    return {
        int(gw) for gw in requested_gws
        if int(gw) in lookup
        and bool(lookup[int(gw)].get("finished"))
        and bool(lookup[int(gw)].get("data_checked"))
    }


def _free_transfers_after(free_before: int, transfers: int, chip: str | None) -> int:
    """Apply FPL's free-transfer carry rule; Wildcard/Free Hit moves do not spend FTs."""
    chip_name = str(chip or "").strip().lower()
    spent = 0 if chip_name in {"wildcard", "freehit"} else max(0, int(transfers))
    return min(5, max(0, int(free_before) - spent) + 1)


def evaluate_snapshot(snapshot: dict, live_by_gw: dict, finished_gws: set[int]) -> list[dict]:
    """Return actual scores only for completed GWs covered by the frozen plan."""
    snapshot = validate_snapshot(snapshot)
    results = []
    initial_ft = int(snapshot.get("settings", {}).get("free_transfers", 1))
    for path_name in ("auto", "best_roll", "no_transfers"):
        free_transfers = initial_ft
        for row in snapshot["paths"].get(path_name, []):
            gw = int(row["gw"])
            moves = row.get("moves", [])
            free_before = free_transfers
            if gw not in finished_gws:
                free_transfers = _free_transfers_after(free_transfers, len(moves), row.get("chip"))
                continue
            if gw not in live_by_gw:
                raise ValueError(f"Completed GW{gw} live data has not been loaded.")
            score = score_lineup(row, snapshot["players"], live_by_gw[gw])
            free_after = _free_transfers_after(free_before, len(moves), row.get("chip"))
            results.append({
                "path": path_name, "gw": gw, **score,
                "projected_net_xp": row.get("projected_net_xp"),
                "planned_transfers": len(moves),
                "free_transfers_before": free_before,
                "free_transfers_after": free_after,
            })
            free_transfers = free_after
    return results


def official_manager_event(event_picks: dict) -> dict:
    """Extract FPL's own event summary without recomputing the manager's score."""
    if not isinstance(event_picks, dict) or not isinstance(event_picks.get("entry_history"), dict):
        raise ValueError("FPL manager picks response has no event history summary.")
    history = event_picks["entry_history"]
    try:
        gross_points = int(history["points"])
        hit_cost = int(history.get("event_transfers_cost", 0))
        return {
            "official_manager_event_points": gross_points,
            "official_transfer_hit_cost": hit_cost,
            "official_manager_net_points": gross_points - hit_cost,
            "official_transfers": int(history.get("event_transfers", 0)),
            "official_points_on_bench": int(history.get("points_on_bench", 0)),
            "official_chip": event_picks.get("active_chip"),
        }
    except (KeyError, TypeError, ValueError):
        raise ValueError("FPL manager event summary contains invalid score fields.")

def official_manager_lineup(event_picks: dict) -> dict:
    """Extract the manager's actual pre-autosub XI and ordered bench from FPL picks."""
    picks = event_picks.get("picks") if isinstance(event_picks, dict) else None
    history = event_picks.get("entry_history") if isinstance(event_picks, dict) else None
    if not isinstance(picks, list) or len(picks) != 15 or not isinstance(history, dict):
        raise ValueError("FPL manager picks response does not contain a complete 15-player lineup.")
    try:
        ordered = sorted(picks, key=lambda pick: int(pick["position"]))
        positions = [int(pick["position"]) for pick in ordered]
        ids = [int(pick["element"]) for pick in ordered]
        captains = [int(pick["element"]) for pick in ordered if pick.get("is_captain")]
        vices = [int(pick["element"]) for pick in ordered if pick.get("is_vice_captain")]
        if positions != list(range(1, 16)) or len(set(ids)) != 15:
            raise ValueError("FPL manager picks contain duplicate players or invalid lineup positions.")
        if len(captains) != 1 or len(vices) != 1 or captains[0] == vices[0]:
            raise ValueError("FPL manager picks must contain one distinct captain and vice-captain.")
        return {
            "gw": int(history["event"]), "xi": ids[:11], "bench": ids[11:],
            "captain": captains[0], "vice": vices[0],
            "hits": int(history.get("event_transfers_cost", 0)),
            "chip": event_picks.get("active_chip"), "moves": [],
        }
    except (KeyError, TypeError, ValueError):
        raise ValueError("FPL manager picks contain invalid lineup fields.")


def compare_results(results: list[dict]) -> list[dict]:
    """Pair recommended and roll/no-transfer scores by GW without filling gaps."""
    index = {(r["path"], int(r["gw"])): r for r in results}
    gameweeks = sorted({int(r["gw"]) for r in results})
    comparisons = []
    for gw in gameweeks:
        recommended = index.get(("auto", gw))
        roll = index.get(("best_roll", gw))
        no_transfer = index.get(("no_transfers", gw))
        if recommended is None:
            continue
        comparisons.append({
            "gw": gw, "recommended_net_points": recommended["net_points"],
            "roll_net_points": roll["net_points"] if roll else None,
            "recommended_minus_roll": recommended["net_points"] - roll["net_points"] if roll else None,
            "no_transfer_net_points": no_transfer["net_points"] if no_transfer else None,
            "recommended_minus_no_transfer": recommended["net_points"] - no_transfer["net_points"] if no_transfer else None,
            "recommended_projected_net_xp": recommended.get("projected_net_xp"),
        })
    return comparisons


def compare_to_official_manager(comparisons: list[dict], manager_by_gw: dict[int, dict]) -> list[dict]:
    """Add a clearly labelled counterfactual comparison to official manager points."""
    output = []
    for row in comparisons:
        item = dict(row)
        manager = manager_by_gw.get(int(row["gw"]), {})
        official = manager.get("official_manager_event_points")
        hit_cost = manager.get("official_transfer_hit_cost")
        item["official_manager_event_points"] = official
        item["official_transfer_hit_cost"] = hit_cost
        item["official_manager_net_points"] = (
            int(official) - int(hit_cost)
            if official is not None and hit_cost is not None else None
        )
        item["official_transfers"] = manager.get("official_transfers")
        item["official_points_on_bench"] = manager.get("official_points_on_bench")
        item["official_chip"] = manager.get("official_chip")
        item["recommended_minus_official_manager"] = (
            int(row["recommended_net_points"]) - int(item["official_manager_net_points"])
            if item["official_manager_net_points"] is not None else None
        )
        lineup_score = manager.get("lineup_score") or {}
        item["official_manager_lineup_net_points"] = lineup_score.get("net_points")
        item["recommended_minus_official_lineup"] = (
            int(row["recommended_net_points"]) - int(lineup_score["net_points"])
            if lineup_score.get("net_points") is not None else None
        )
        item["official_lineup_score_delta"] = (
            int(lineup_score["net_points"]) - int(item["official_manager_net_points"])
            if lineup_score.get("net_points") is not None
            and item["official_manager_net_points"] is not None else None
        )
        item["official_lineup_selection_regret"] = lineup_score.get("lineup_selection_regret")
        item["official_lineup_captaincy_regret"] = lineup_score.get("captaincy_regret")
        output.append(item)
    return output



def official_transfers_by_gw(transfers: list[dict]) -> dict[int, list[dict]]:
    """Normalize the public FPL transfer-history endpoint into event-indexed moves."""
    if not isinstance(transfers, list):
        raise ValueError("FPL transfer history has an unexpected format.")
    grouped = {}
    for item in transfers:
        if not isinstance(item, dict):
            raise ValueError("FPL transfer history contains an invalid row.")
        try:
            gw = int(item["event"])
            incoming = int(item["element_in"])
            outgoing = int(item["element_out"])
            if gw < 1 or incoming < 1 or outgoing < 1 or incoming == outgoing:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise ValueError("FPL transfer history contains invalid event or player IDs.")
        grouped.setdefault(gw, []).append({
            "out": outgoing, "in": incoming,
            "element_in_cost": item.get("element_in_cost"),
            "element_out_cost": item.get("element_out_cost"),
            "time": item.get("time"),
        })
    for rows in grouped.values():
        rows.sort(key=lambda move: str(move.get("time") or ""))
    return grouped


def compare_transfer_decisions(snapshot: dict, official_by_gw: dict[int, list[dict]],
                               manager_by_gw: dict[int, dict] | None = None) -> list[dict]:
    """Compare frozen AI transfer pairs with official manager transfers, without hindsight edits."""
    snapshot = validate_snapshot(snapshot)
    output = []
    for row in snapshot["paths"].get("auto", []):
        gw = int(row["gw"])
        if gw not in official_by_gw:
            continue
        ai_moves = [{"out": int(move["out"]), "in": int(move["in"])}
                    for move in row.get("moves", [])]
        official_moves = [{"out": int(move["out"]), "in": int(move["in"])}
                          for move in official_by_gw[gw]]
        ai_pairs = sorted((move["out"], move["in"]) for move in ai_moves)
        official_pairs = sorted((move["out"], move["in"]) for move in official_moves)
        manager = (manager_by_gw or {}).get(gw, {})
        chip = manager.get("official_chip")
        output.append({
            "gw": gw,
            "ai_transfer_count": len(ai_moves),
            "official_transfer_count": len(official_moves),
            "ai_transfer_pairs": ai_pairs,
            "official_transfer_pairs": official_pairs,
            "exact_transfer_match": ai_pairs == official_pairs,
            "ai_roll_recommended": len(ai_moves) == 0,
            "manager_rolled": len(official_moves) == 0,
            "roll_decision_match": (len(ai_moves) == 0) == (len(official_moves) == 0),
            "ai_planned_hit_cost": int(row.get("hits", 0)),
            "official_hit_cost": manager.get("official_transfer_hit_cost"),
            "official_chip": chip,
        })
    return output


def aggregate_decision_performance(comparisons: list[dict]) -> list[dict]:
    """Aggregate completed-GW point outcomes per frozen snapshot, preserving missing coverage."""
    grouped = {}
    for row in comparisons:
        label = str(row.get("Snapshot") or "Combined")
        grouped.setdefault(label, []).append(row)

    output = []
    for label, rows in sorted(grouped.items()):
        def total(field):
            values = [float(row[field]) for row in rows if row.get(field) is not None]
            return round(sum(values), 1) if values else None

        def delta(field, left, right):
            pairs = [(row.get(left), row.get(right)) for row in rows
                     if row.get(left) is not None and row.get(right) is not None]
            return round(sum(float(a) - float(b) for a, b in pairs), 1) if pairs else None

        output.append({
            "Snapshot": label,
            "Completed GWs": len(rows),
            "AI net points": total("AI recommended net points"),
            "Roll-first net points": total("Roll-first net points"),
            "AI vs roll-first": delta("AI minus roll-first",
                                       "AI recommended net points", "Roll-first net points"),
            "No-transfer net points": total("No-transfer net points"),
            "AI vs no-transfer": delta("AI minus no-transfer",
                                        "AI recommended net points", "No-transfer net points"),
            "Official manager net points": total("Official net points (after hits)"),
            "AI vs official manager": delta("AI minus official net",
                                             "AI recommended net points", "Official net points (after hits)"),
        })
    return output


def aggregate_horizon_outcomes(path_scores: list[dict]) -> list[dict]:
    """Aggregate realized multi-GW path points, transfer costs and FT flexibility."""
    grouped = {}
    for row in path_scores:
        label = str(row.get("Snapshot") or "Combined")
        path = str(row.get("Path") or row.get("path") or "")
        if path not in {"auto", "best_roll", "no_transfers"}:
            continue
        grouped.setdefault((label, path), []).append(row)

    output = []
    for (snapshot, path), rows in sorted(grouped.items()):
        rows = sorted(rows, key=lambda item: int(item["GW"] if "GW" in item else item["gw"]))
        def total(field):
            values = [float(row[field]) for row in rows if row.get(field) is not None]
            return round(sum(values), 1) if values else None
        last = rows[-1]
        output.append({
            "Snapshot": snapshot,
            "Plan path": {"auto": "AI recommended", "best_roll": "Roll-first",
                          "no_transfers": "No transfers"}[path],
            "Completed GWs": len(rows),
            "Actual net points": total("Actual net points") if "Actual net points" in rows[0]
                                 else total("net_points"),
            "Projected net xP": total("Projected net xP") if "Projected net xP" in rows[0]
                                else total("projected_net_xp"),
            "Transfers made": total("Transfers") if "Transfers" in rows[0]
                              else total("planned_transfers"),
            "Hit points paid": total("Hits") if "Hits" in rows[0] else total("hits"),
            "FT at end": last.get("FT after", last.get("free_transfers_after")),
            "FT entering last scored GW": last.get("FT before", last.get("free_transfers_before")),
        })
    return output


def aggregate_transfer_outcomes(comparisons: list[dict]) -> list[dict]:
    """Summarize frozen AI transfer/roll cohorts against same-GW alternatives.

    Cohorts are based on the AI's pre-deadline plan, not actual manager actions.
    Chip weeks are separated using the official event chip and are not mixed
    into ordinary transfer/roll results.
    """
    grouped = {}
    for row in comparisons:
        chip = str(row.get("Official chip") or "").strip().lower()
        if chip:
            cohort = f"Chip: {chip}"
        else:
            try:
                moves = int(row.get("AI planned transfers"))
                hits = int(row.get("AI planned hit cost", 0))
            except (TypeError, ValueError):
                continue
            cohort = "AI rolled" if moves == 0 else ("AI hit" if hits > 0 else "AI transferred (no hit)")
        grouped.setdefault((str(row.get("Snapshot") or "Combined"), cohort), []).append(row)

    output = []
    for (snapshot, cohort), rows in sorted(grouped.items()):
        def total(field):
            values = [float(row[field]) for row in rows if row.get(field) is not None]
            return round(sum(values), 1) if values else None

        def delta(left, right):
            pairs = [(row.get(left), row.get(right)) for row in rows
                     if row.get(left) is not None and row.get(right) is not None]
            return round(sum(float(a) - float(b) for a, b in pairs), 1) if pairs else None

        output.append({
            "Snapshot": snapshot,
            "AI decision cohort": cohort,
            "Completed GWs": len(rows),
            "AI planned transfers": total("AI planned transfers"),
            "AI hit cost": total("AI planned hit cost"),
            "AI net points": total("AI recommended net points"),
            "Roll-first net points": total("Roll-first net points"),
            "AI vs roll-first": delta("AI recommended net points", "Roll-first net points"),
            "No-transfer net points": total("No-transfer net points"),
            "AI vs no-transfer": delta("AI recommended net points", "No-transfer net points"),
        })
    return output

def evaluate_minutes_forecasts(snapshot: dict, live_by_gw: dict,
                               finished_gws: set[int]) -> list[dict]:
    """Measure frozen expected minutes against official completed-GW minutes.

    Only snapshots that actually contain pre-deadline forecasts are evaluated.
    Missing player rows are not silently treated as zero; FPL live data must
    contain the player before that observation is included.
    """
    snapshot = validate_snapshot(snapshot)
    forecasts = snapshot.get("minutes_forecasts") or {}
    results = []
    for gw_text, player_forecasts in forecasts.items():
        gw = int(gw_text)
        if gw not in finished_gws:
            continue
        live = live_by_gw.get(gw)
        if not isinstance(live, dict) or not isinstance(live.get("elements"), list):
            continue
        actuals = {}
        for item in live["elements"]:
            try:
                actuals[int(item["id"])] = int(item["stats"]["minutes"])
            except (KeyError, TypeError, ValueError):
                continue
        errors = []
        for pid_text, forecast in player_forecasts.items():
            pid = int(pid_text)
            if pid not in actuals:
                continue
            expected = float(forecast)
            actual = actuals[pid]
            errors.append((expected, actual))
        if not errors:
            continue
        results.append({
            "gw": gw,
            "sample_size": len(errors),
            "mae_minutes": round(sum(abs(expected-actual) for expected,actual in errors)/len(errors), 2),
            "bias_minutes": round(sum(expected-actual for expected,actual in errors)/len(errors), 2),
            "forecast_average": round(sum(x for x,_ in errors)/len(errors), 2),
            "actual_average": round(sum(y for _,y in errors)/len(errors), 2),
        })
    return sorted(results, key=lambda row: row["gw"])
