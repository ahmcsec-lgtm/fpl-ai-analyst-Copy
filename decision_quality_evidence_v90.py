"""V9.0 Phase 2 decision-evidence audit.

Reads the existing V8.7 frozen-decision report. Live captures and historical
replays remain separate; small samples are labelled exploratory, never evidence
for changing production decision logic.
"""
from __future__ import annotations

import json
from pathlib import Path
import argparse

MIN_DECISIONS = 30


def wilson_interval(successes: int, n: int, z: float = 1.96):
    if n <= 0:
        return None
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    margin = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / denom
    return [round(max(0.0, centre - margin), 4), round(min(1.0, centre + margin), 4)]


def _metric(n: int, **values):
    return {
        "n": int(n),
        "evidence_status": "EXPLORATORY" if n < MIN_DECISIONS else "MINIMUM_SAMPLE_MET",
        **values,
    }


def audit_group(group: dict) -> dict:
    transfer = group.get("transfer") or {}
    transfer_n = int(transfer.get("n") or 0)
    correct_rate = transfer.get("correct_rate")
    successes = round(float(correct_rate) * transfer_n) if correct_rate is not None else 0

    captain = group.get("captain") or {}
    captain_n = int(captain.get("n") or 0)

    strategies = []
    for row in group.get("strategies") or []:
        n = int(row.get("n") or 0)
        strategies.append(_metric(
            n, strategy=row.get("strategy"), reference=row.get("reference"),
            average_gain=row.get("avg_gain"), win_rate=row.get("win_rate"),
        ))

    chips = []
    for row in group.get("chip_counterfactuals") or []:
        n = int(row.get("n") or 0)
        chips.append(_metric(
            n, chip=row.get("chip"), horizon_weeks=row.get("horizon_weeks"),
            average_gain=row.get("avg_gain"), win_rate=row.get("win_rate"),
        ))

    return {
        "captured": int(group.get("captured") or 0),
        "evaluated": int(group.get("evaluated") or 0),
        "pending": int(group.get("pending") or 0),
        "transfer": _metric(
            transfer_n, correct_rate=correct_rate,
            correctness_wilson_95=wilson_interval(successes, transfer_n),
            average_chosen_gain=transfer.get("average_chosen_gain"),
            roll_n=int(transfer.get("roll_n") or 0),
            transfer_n=int(transfer.get("transfer_n") or 0),
        ),
        "captain": _metric(
            captain_n, average_regret=captain.get("average_regret"),
            average_bonus=captain.get("average_bonus"),
        ),
        "strategies": strategies,
        "chips": chips,
        "promotion_eligible": False,
        "promotion_note": "This audit measures evidence volume only; it does not validate the V9.0 calibrated playing-time counterfactual.",
    }


def build_report(source: dict) -> dict:
    seasons = {}
    for season, modes in (source.get("seasons") or {}).items():
        seasons[season] = {}
        for mode in ("live", "replay"):
            if mode in modes:
                seasons[season][mode] = audit_group(modes[mode])
    return {
        "schema": 1,
        "audit": "V9.0 Phase 2 decision evidence readiness",
        "minimum_sample_per_metric": MIN_DECISIONS,
        "live_and_replay_pooled": False,
        "production_parameters_changed": False,
        "seasons": seasons,
        "limitations": [
            "The current V8.7 archive is an independent reference-squad experiment, not a season-long record of one manager.",
            "Overlapping multiweek horizons are correlated and must not be counted as independent Gameweek trials.",
            "A minimum sample count is necessary but not sufficient for promotion; chronological out-of-sample improvement and no material downside regressions are still required.",
            "This readiness audit does not claim that V9.0 playing-time calibration improves points, lineups, captaincy or transfers.",
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("data/learning_v87/report.json"))
    parser.add_argument("--output", type=Path, default=Path("decision_quality_evidence_v90_report.json"))
    args = parser.parse_args()
    source = json.loads(args.input.read_text(encoding="utf-8"))
    report = build_report(source)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\\n", encoding="utf-8")
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
