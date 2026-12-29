"""Walk-forward audit of historical expected-minutes baselines.

Diagnostic only: this never changes live model weights or transfer decisions.
"""
from pathlib import Path
import json
import requests
import pandas as pd

from ml_v81 import SOURCE, SEASONS, historical_frame

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".minutes-audit-cache"
OUTPUT = ROOT / "minutes_backtest_report.json"
CANDIDATES = ("minutes_5", "minutes_season_prior", "minutes_season_recent_blend")


def score(actual, predicted):
    errors = [float(p) - float(a) for a, p in zip(actual, predicted)]
    if not errors:
        return {"n": 0, "mae": None, "rmse": None, "bias": None}
    return {
        "n": len(errors),
        "mae": round(sum(abs(e) for e in errors) / len(errors), 3),
        "rmse": round((sum(e * e for e in errors) / len(errors)) ** .5, 3),
        "bias": round(sum(errors) / len(errors), 3),
    }


def load_seasons(cache=CACHE):
    cache.mkdir(parents=True, exist_ok=True)
    frames = []
    sources = []
    skipped = []
    for season in SEASONS:
        path = cache / f"{season}.csv"
        try:
            if not path.exists():
                response = requests.get(SOURCE.format(season), timeout=(15, 120))
                response.raise_for_status()
                path.write_bytes(response.content)
            raw = pd.read_csv(path, low_memory=False)
            frame = historical_frame(raw, season)
            frames.append(frame)
            import hashlib
            sources.append({"season": season, "rows": len(frame),
                            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                            "url": SOURCE.format(season)})
        except (requests.RequestException, ValueError, OSError, pd.errors.ParserError) as exc:
            skipped.append({"season": season, "reason": str(exc)[:240]})
            print("Skipped", season, str(exc), flush=True)
    if len(frames) < 3:
        raise RuntimeError("Need at least three valid historical seasons for a reliable audit.")
    return pd.concat(frames, ignore_index=True), sources, skipped

def audit(frame):
    report = {"scope": "single-fixture player-GWs with at least three prior observations",
              "availability_adjusted": False, "production_parameters_changed": False,
              "seasons": {}, "position_slices": {}}
    for season in sorted(frame.season.unique()):
        subset = frame[frame.season == season]
        report["seasons"][season] = {
            name: score(subset.minutes, subset[name]) for name in CANDIDATES
        }
    for position, group in frame.groupby("position"):
        report["position_slices"][str(int(position))] = {
            name: score(group.minutes, group[name]) for name in CANDIDATES
        }
    report["overall"] = {
        name: score(frame.minutes, frame[name]) for name in CANDIDATES
    }
    return report


def main():
    frame, sources, skipped = load_seasons()
    report = audit(frame)
    report["sources"] = sources
    report["skipped_seasons"] = skipped
    OUTPUT.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
