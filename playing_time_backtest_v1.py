"""Walk-forward audit of the live playing-time scenario mixture.

Diagnostic only. Historical pre-deadline injury/news snapshots are unavailable in
this source, so the audit deliberately models healthy-player usage only.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd
import requests

from ml_v81 import SEASONS, SOURCE, historical_frame
import fpl_engine as engine

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".playing-time-audit-cache"
OUTPUT = ROOT / "playing_time_backtest_report.json"
REQUIRED = {"element", "GW", "position", "team", "fixture", "kickoff_time",
            "minutes", "starts", "value", "total_points"}
CLASSES = ("out", "cameo", "start")
EPSILON = 1e-9


def _score_rows(rows: list[dict]) -> dict:
    """Score multiclass scenario probabilities and unconditional minutes."""
    if not rows:
        return {"n": 0, "accuracy": None, "brier": None, "log_loss": None,
                "minutes_mae": None, "minutes_rmse": None, "minutes_bias": None,
                "class_metrics": {}, "reliability": {}}
    errors = [float(r["expected_minutes"]) - float(r["actual_minutes"]) for r in rows]
    briers, losses, correct = [], [], 0
    class_metrics, reliability = {}, {}
    for row in rows:
        probs = {name: max(EPSILON, min(1.0, float(row["p_" + name])))
                 for name in CLASSES}
        total = sum(probs.values())
        probs = {name: value / total for name, value in probs.items()}
        actual = row["actual_class"]
        briers.append(sum((probs[name] - (1.0 if name == actual else 0.0)) ** 2
                          for name in CLASSES))
        losses.append(-__import__("math").log(probs[actual]))
        correct += int(max(probs, key=probs.get) == actual)
    for name in CLASSES:
        class_brier = []
        bins = []
        for row in rows:
            p = max(0.0, min(1.0, float(row["p_" + name])))
            class_brier.append((p - (1.0 if row["actual_class"] == name else 0.0)) ** 2)
        for lower in range(0, 10):
            upper = lower + 1
            group = [r for r in rows
                     if lower / 10 <= float(r["p_" + name]) < upper / 10]
            if group:
                bins.append({
                    "range": f"{lower/10:.1f}-{upper/10:.1f}",
                    "n": len(group),
                    "predicted": round(sum(float(r["p_" + name]) for r in group) / len(group), 4),
                    "observed": round(sum(r["actual_class"] == name for r in group) / len(group), 4),
                })
        class_metrics[name] = {"brier": round(sum(class_brier) / len(class_brier), 5),
                               "observed_rate": round(sum(r["actual_class"] == name for r in rows) / len(rows), 4),
                               "mean_probability": round(sum(float(r["p_" + name]) for r in rows) / len(rows), 4)}
        reliability[name] = bins
    return {
        "n": len(rows),
        "accuracy": round(correct / len(rows), 4),
        "brier": round(sum(briers) / len(briers), 5),
        "log_loss": round(sum(losses) / len(losses), 5),
        "minutes_mae": round(sum(abs(e) for e in errors) / len(errors), 3),
        "minutes_rmse": round((sum(e * e for e in errors) / len(errors)) ** .5, 3),
        "minutes_bias": round(sum(errors) / len(errors), 3),
        "class_metrics": class_metrics,
        "reliability": reliability,
    }


def score_predictions(rows: list[dict]) -> dict:
    """Public pure scoring helper, also used by regression tests."""
    return _score_rows(rows)


def _historical_predictions(raw: pd.DataFrame, season: str) -> list[dict]:
    missing = REQUIRED - set(raw.columns)
    if missing:
        raise ValueError(f"{season}: missing required columns {sorted(missing)}")
    # Reuse the established season validation and its no-leakage data checks.
    historical_frame(raw, season)
    data = raw.copy()
    for field in ("element", "GW", "fixture", "minutes", "starts", "value", "total_points"):
        data[field] = pd.to_numeric(data[field], errors="coerce")
    data["kickoff_time"] = pd.to_datetime(data["kickoff_time"], utc=True, errors="coerce")
    data = data.dropna(subset=["element", "GW", "fixture", "minutes", "starts",
                               "kickoff_time", "team", "position", "value", "total_points"])
    data["position"] = data["position"].astype(str).str.upper().map(
        {"GK": 1, "GKP": 1, "DEF": 2, "MID": 3, "FWD": 4})
    data = data.dropna(subset=["position"])
    data["element"] = data["element"].astype(int)
    data["GW"] = data["GW"].astype(int)
    data["fixture"] = data["fixture"].astype(int)
    data["minutes"] = data["minutes"].clip(0, 130)
    data["starts"] = data["starts"].clip(0, 1)
    team_ids = {name: index + 1 for index, name in enumerate(sorted(data.team.unique()))}

    # Index once per player/team. The previous row-wise full-frame filters made
    # the walk-forward pass quadratic on the multi-season source.
    data = data.sort_values(["kickoff_time", "fixture"])
    player_history = {
        int(player_id): group.sort_values(["kickoff_time", "fixture"])
        for player_id, group in data.groupby("element", sort=False)
    }
    team_fixture_counts = {}
    team_fixtures = data.drop_duplicates(["team", "fixture"])
    for team, group in team_fixtures.groupby("team", sort=False):
        team_fixture_counts[str(team)] = {
            int(gw): int(count)
            for gw, count in group.groupby("GW")["fixture"].nunique().items()
        }

    output = []
    for (player_id, gw), target_group in data.groupby(["element", "GW"], sort=True):
        # Keep single-fixture player-GWs so each forecast maps to one outcome.
        if len(target_group) != 1:
            continue
        target = target_group.iloc[0]
        team = str(target["team"])
        history_all = player_history[int(player_id)]
        history = history_all[history_all.GW < gw]
        team_games = sum(count for match_gw, count in team_fixture_counts[team].items()
                         if match_gw < gw)
        if len(history) < 3 or team_games < 3:
            continue
        recent = history.tail(5)
        player = {
            "id": int(player_id),
            "team": team_ids[team],
            "element_type": int(target["position"]),
            "now_cost": int(max(0, target["value"])),
            "status": "a",
            "chance_of_playing_next_round": None,
            "minutes": float(history.minutes.sum()),
            "starts": float(history.starts.sum()),
            "appearances": int((history.minutes > 0).sum()),
            "_ajk_recent_minutes": float(recent.minutes.mean()),
            "_ajk_recent_matches": int(len(recent)),
            "_ajk_recent_played": int((recent.minutes > 0).sum()),
        }
        # The model reads team games from its shared context. Use the same
        # historical pre-GW count for this player, with availability held healthy.
        engine._MODEL["games"] = {team_ids[team]: team_games}
        engine._MODEL["cache"] = {}
        engine.configure_availability_context(
            [{"id": int(gw), "finished": False, "deadline_time": None}],
            next_gw=int(gw))
        mixture = engine.playing_time_scenarios(player, int(gw))
        actual_minutes = float(target["minutes"])
        prior_minutes = float(history.minutes.sum())
        prior_appearance_points = float(sum(
            2 if float(value) >= 60 else 1
            for value in history.minutes if float(value) > 0
        ))
        prior_nonappearance_ppm = (
            (float(history.total_points.sum()) - prior_appearance_points) / prior_minutes
            if prior_minutes > 0 else 0.0
        )
        scenario_minutes = {name: 0.0 for name in CLASSES}
        scenario_minutes["cameo"] = float(mixture["scenarios"][1][1])
        scenario_minutes["start"] = float(mixture["scenarios"][2][1])
        if int(target["starts"]) > 0:
            actual_class = "start"
        elif actual_minutes > 0:
            actual_class = "cameo"
        else:
            actual_class = "out"
        output.append({
            "season": season,
            "gw": int(gw),
            "position": int(target["position"]),
            "actual_class": actual_class,
            "actual_minutes": actual_minutes,
            "expected_minutes": float(mixture["mean_minutes"]),
            "p_out": float(mixture["out"]),
            "p_cameo": float(mixture["cameo"]),
            "p_start": float(mixture["start"]),
            "recent_matches": int(len(recent)),
            "recent_played": int((recent.minutes > 0).sum()),
            "actual_points": float(target["total_points"]),
            "prior_nonappearance_ppm": float(prior_nonappearance_ppm),
            "minutes_out": scenario_minutes["out"],
            "minutes_cameo": scenario_minutes["cameo"],
            "minutes_start": scenario_minutes["start"],
        })
    return output

def load_seasons(cache: Path = CACHE) -> tuple[list[dict], list[dict], list[dict]]:
    cache.mkdir(parents=True, exist_ok=True)
    predictions, sources, skipped = [], [], []
    for season in SEASONS:
        path = cache / f"{season}.csv"
        try:
            if not path.exists():
                response = requests.get(SOURCE.format(season), timeout=(15, 120))
                response.raise_for_status()
                path.write_bytes(response.content)
            raw = pd.read_csv(path, low_memory=False)
            rows = _historical_predictions(raw, season)
            if len(rows) < 1000:
                raise ValueError(f"insufficient eligible player-fixtures: {len(rows)}")
            predictions.extend(rows)
            sources.append({"season": season, "rows": len(rows),
                            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                            "url": SOURCE.format(season)})
            print(f"Imported {season}: {len(rows)} eligible forecasts", flush=True)
        except (requests.RequestException, ValueError, OSError, pd.errors.ParserError) as exc:
            skipped.append({"season": season, "reason": str(exc)[:240]})
            print(f"Skipped {season}: {exc}", flush=True)
    valid = {row["season"] for row in predictions}
    if len(valid) < 2:
        raise RuntimeError("Need at least two valid historical seasons; no production settings changed.")
    return predictions, sources, skipped


def _calibration_features(rows: list[dict]) -> list[list[float]]:
    from math import log
    features = []
    for row in rows:
        probabilities = [max(EPSILON, float(row["p_" + name])) for name in CLASSES]
        total = sum(probabilities)
        probabilities = [value / total for value in probabilities]
        position = int(row["position"])
        recent_matches = max(0, int(row.get("recent_matches", 0)))
        recent_played = max(0, min(recent_matches, int(row.get("recent_played", 0))))
        recent_rate = recent_played / recent_matches if recent_matches else 0.5
        recent_sample = min(1.0, recent_matches / 5.0)
        features.append([log(value) for value in probabilities] +
                        [float(position == candidate) for candidate in (1, 2, 3, 4)] +
                        [recent_rate, recent_sample])
    return features


def _fit_calibrated_rows(train: list[dict], holdout: list[dict]) -> list[dict] | None:
    if not train or not holdout or {row["actual_class"] for row in train} != set(CLASSES):
        return None
    from sklearn.linear_model import LogisticRegression
    labels = {name: index for index, name in enumerate(CLASSES)}
    model = LogisticRegression(C=1.0, max_iter=1000, solver="lbfgs")
    model.fit(_calibration_features(train), [labels[row["actual_class"]] for row in train])
    probabilities = model.predict_proba(_calibration_features(holdout))
    class_columns = {int(label): index for index, label in enumerate(model.classes_)}
    calibrated = []
    for row, values in zip(holdout, probabilities):
        item = dict(row)
        for name, label in labels.items():
            item["p_" + name] = float(values[class_columns[label]])
        calibrated.append(item)
    return calibrated


def _points_metrics(rows: list[dict]) -> dict:
    """Score a points proxy using prior scoring rate and scenario appearance points.

    This isolates probability reweighting; it is not a full FPL points simulator.
    """
    if not rows or not all("actual_points" in row for row in rows):
        return {"n": 0, "mae": None, "rmse": None, "bias": None}
    from math import isfinite
    errors = []
    for row in rows:
        try:
            actual_points = float(row["actual_points"])
            rate = float(row.get("prior_nonappearance_ppm", 0.0))
            probs = {name: max(0.0, float(row["p_" + name])) for name in CLASSES}
            minutes_by_class = {
                name: max(0.0, float(row.get("minutes_" + name, 0.0)))
                for name in CLASSES
            }
        except (KeyError, TypeError, ValueError):
            continue
        if not all(isfinite(value) for value in [actual_points, rate, *probs.values(), *minutes_by_class.values()]):
            continue
        total = sum(probs.values())
        if total <= 0:
            continue
        expected = 0.0
        for name in CLASSES:
            minutes = minutes_by_class[name]
            appearance = 0.0 if name == "out" else (2.0 if minutes >= 60 else 1.0)
            expected += (probs[name] / total) * (appearance + rate * minutes)
        errors.append(expected - actual_points)
    if not errors:
        return {"n": 0, "mae": None, "rmse": None, "bias": None}
    return {
        "n": len(errors),
        "mae": round(sum(abs(error) for error in errors) / len(errors), 4),
        "rmse": round((sum(error * error for error in errors) / len(errors)) ** 0.5, 4),
        "bias": round(sum(errors) / len(errors), 4),
    }


def _calibration_comparison(train: list[dict], holdout: list[dict]) -> dict | None:
    calibrated = _fit_calibrated_rows(train, holdout)
    if calibrated is None:
        return None
    raw_metrics = _score_rows(holdout)
    calibrated_metrics = _score_rows(calibrated)
    return {
        "training_n": len(train),
        "holdout_n": len(holdout),
        "raw": raw_metrics,
        "calibrated": calibrated_metrics,
        "brier_improved": calibrated_metrics["brier"] < raw_metrics["brier"],
        "log_loss_improved": calibrated_metrics["log_loss"] < raw_metrics["log_loss"],
        "points_counterfactual": {
            "method": "prior-history non-appearance points per minute plus scenario-specific appearance points; isolates probability reweighting",
            "raw": (raw_points := _points_metrics(holdout)),
            "calibrated": (calibrated_points := _points_metrics(calibrated)),
            "mae_improved": (
                calibrated_points["mae"] is not None
                and raw_points["mae"] is not None
                and calibrated_points["mae"] < raw_points["mae"]
            ),
        },
        "by_position": {
            str(position): {
                "raw": _score_rows([r for r in holdout if r["position"] == position]),
                "calibrated": _score_rows([r for r in calibrated if r["position"] == position]),
            }
            for position in (1, 2, 3, 4)
            if any(r["position"] == position for r in holdout)
        },
    }


def calibrate_holdout(rows: list[dict]) -> dict | None:
    """Fit a shadow calibrator on earlier seasons and validate without leakage."""
    seasons = sorted({row["season"] for row in rows})
    if len(seasons) < 2:
        return None
    training_seasons, holdout_season = seasons[:-1], seasons[-1]
    train = [row for row in rows if row["season"] in training_seasons]
    holdout = [row for row in rows if row["season"] == holdout_season]
    cross_season = _calibration_comparison(train, holdout)
    if cross_season is None:
        return None

    # A second, chronological split checks that the mapping is not merely
    # learning a single season-wide distribution shift.
    first_season = seasons[0]
    first_rows = [row for row in rows if row["season"] == first_season]
    early = [row for row in first_rows if int(row["gw"]) <= 19]
    late = [row for row in first_rows if int(row["gw"]) > 19]
    within_season = _calibration_comparison(early, late)
    return {
        "training_seasons": training_seasons,
        "holdout_season": holdout_season,
        "method": "multinomial logistic recalibration using log scenario probabilities, position one-hot and recent participation rate/sample; fit only on earlier observations",
        **cross_season,
        "within_season_validation": {
            "season": first_season,
            "training_gameweeks": "1-19",
            "holdout_gameweeks": "20-38",
            **within_season,
        } if within_season else None,
        "production_parameters_changed": False,
    }

def build_report(rows: list[dict], sources: list[dict], skipped: list[dict]) -> dict:
    report = {
        "scope": "single-fixture player-GWs with at least three prior player rows and three prior team fixtures",
        "availability_adjusted": False,
        "points_counterfactual_scope": "prior-history points-per-minute proxy with scenario-specific appearance points; not a full points simulator and not used in production",
        "actual_start_definition": "starts > 0 in the historical match row",
        "scenario_definition": "engine out/cameo/start mixture with FPL status held available",
        "production_parameters_changed": False,
        "sources": sources,
        "skipped_seasons": skipped,
        "seasons_used": sorted({row["season"] for row in rows}),
        "overall": _score_rows(rows),
        "holdout_calibration": calibrate_holdout(rows),
        "recently_active_cohort": {
            "definition": "at least four appearances in the last five prior player-fixtures; this is a usage proxy, not an injury-status label",
            "n": sum(1 for row in rows if row.get("recent_matches") == 5 and row.get("recent_played", 0) >= 4),
            "overall": _score_rows([row for row in rows if row.get("recent_matches") == 5 and row.get("recent_played", 0) >= 4]),
            "holdout_calibration": calibrate_holdout([row for row in rows if row.get("recent_matches") == 5 and row.get("recent_played", 0) >= 4]),
        },
        "by_season": {},
        "by_position": {},
    }
    for season in sorted({row["season"] for row in rows}):
        report["by_season"][season] = _score_rows([r for r in rows if r["season"] == season])
    for position in (1, 2, 3, 4):
        subset = [r for r in rows if r["position"] == position]
        if subset:
            report["by_position"][str(position)] = _score_rows(subset)
    return report


def main() -> None:
    rows, sources, skipped = load_seasons()
    report = build_report(rows, sources, skipped)
    OUTPUT.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()