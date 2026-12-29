"""Private, user-controlled snapshots of personal FPL decisions.

Snapshots are downloaded by the manager and are never written to the public
repository, GitHub Actions archive, or application filesystem.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json

SCHEMA = 1


def _canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      allow_nan=False, separators=(",", ":")).encode("utf-8")


def _unique_ids(values, label: str) -> list[int]:
    ids = [int(value) for value in values]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{label} contains duplicate player IDs")
    return ids


def _validate_path_squads(paths: dict, starting_ids: list[int], initial_ft: int) -> None:
    """Validate squad continuity and per-Gameweek FPL transfer-hit accounting."""
    for name, rows in paths.items():
        current = set(starting_ids)
        ft_before = int(initial_ft)
        previous_gw = 0
        for row in rows:
            gw = int(row["gw"])
            if gw <= previous_gw:
                raise ValueError(f"{name} path Gameweeks must be strictly increasing.")
            previous_gw = gw
            seen_out, seen_in = set(), set()
            for move in row.get("moves", []):
                outgoing, incoming = int(move["out"]), int(move["in"])
                if outgoing in seen_out or incoming in seen_in:
                    raise ValueError(f"{name} path contains conflicting transfers in one Gameweek.")
                if outgoing not in current or incoming in current:
                    raise ValueError(f"{name} path transfers do not match the squad carried from the prior Gameweek.")
                seen_out.add(outgoing)
                seen_in.add(incoming)
                current.remove(outgoing)
                current.add(incoming)
            xi = [int(pid) for pid in row.get("xi", [])]
            bench = [int(pid) for pid in row.get("bench", [])]
            lineup = set(xi) | set(bench)
            if len(xi) != 11 or len(bench) != 4 or len(lineup) != 15 or lineup != current:
                raise ValueError(
                    f"{name} path GW{gw} lineup does not match the squad after its recorded transfers."
                )
            captain, vice = int(row["captain"]), int(row["vice"])
            if captain == vice or captain not in xi or vice not in xi:
                raise ValueError(f"{name} path GW{gw} captain and vice must be different starting XI players.")
            hits = int(row.get("hits", 0))
            expected_hits = 4 * max(0, len(row.get("moves", [])) - ft_before)
            if hits != expected_hits:
                raise ValueError(
                    f"{name} path GW{gw} hit cost does not match its free transfers and moves."
                )
            ft_before = min(5, max(0, ft_before - len(row.get("moves", []))) + 1)


def build_snapshot(*, team_id: int, season: str, gw: int, deadline_utc: str,
                   squad: list[dict], bank: int, free_transfers: int,
                   strategy: str, horizon: int, allow_hits: bool,
                   max_transfers: int, advice: dict, players: list[dict],
                   minutes_forecasts: dict | None = None,
                   captured_utc: str | None = None) -> dict:
    """Freeze the personal inputs, recommendation and exact candidate lineups."""
    if not isinstance(advice, dict) or not isinstance(advice.get("decision_audit"), dict):
        raise ValueError("Decision audit is unavailable; re-run Analyse to create a snapshot.")
    if len(squad) != 15:
        raise ValueError("A personal snapshot requires the complete 15-player planning squad.")
    squad_ids = _unique_ids([p["id"] for p in squad], "Starting squad")
    market = {int(p["id"]): p for p in players}
    if len(market) != len(players):
        raise ValueError("Player market contains duplicate IDs")

    paths = advice["decision_audit"].get("paths") or {}
    if not {"auto", "best_roll", "no_transfers"}.issubset(paths):
        raise ValueError("Decision audit is missing the recommended or roll comparison paths.")
    _validate_path_squads(paths, squad_ids, int(free_transfers))

    involved = set(squad_ids)
    for path in paths.values():
        for week in path:
            involved.update(int(pid) for pid in week.get("xi", []))
            involved.update(int(pid) for pid in week.get("bench", []))
            for move in week.get("moves", []):
                involved.add(int(move["out"]))
                involved.add(int(move["in"]))
    missing = involved.difference(market)
    if missing:
        raise ValueError("Decision snapshot references players missing from the current market.")

    player_meta = {}
    for pid in sorted(involved):
        p = market[pid]
        player_meta[str(pid)] = {
            "id": pid,
            "name": str(p.get("web_name") or p.get("name") or pid),
            "position": int(p["element_type"]),
            "club": int(p["team"]),
            "now_cost": int(p.get("now_cost", 0)),
        }

    frozen_paths = {}
    for name, rows in paths.items():
        frozen_rows = []
        for row in rows:
            frozen_rows.append({
                "gw": int(row["gw"]),
                "xi": _unique_ids(row.get("xi", []), f"{name} XI"),
                "bench": _unique_ids(row.get("bench", []), f"{name} bench"),
                "captain": int(row["captain"]),
                "vice": int(row["vice"]),
                "hits": int(row.get("hits", 0)),
                "chip": row.get("chip"),
                "moves": [{"out": int(m["out"]), "in": int(m["in"])}
                          for m in row.get("moves", [])],
                "projected_net_xp": float(row.get("projected_net_xp", 0.0)),
            })
        frozen_paths[name] = frozen_rows

    if not season or not 1 <= int(gw) <= 38 or not 1 <= int(horizon) <= 6:
        raise ValueError("Invalid season, Gameweek, or planning horizon.")
    if int(bank) < 0 or not 0 <= int(free_transfers) <= 5:
        raise ValueError("Invalid bank or free-transfer balance.")

    captured = captured_utc or datetime.now(timezone.utc).isoformat()
    try:
        deadline_dt = datetime.fromisoformat(str(deadline_utc).replace("Z", "+00:00"))
        captured_dt = datetime.fromisoformat(str(captured).replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("Snapshot requires valid ISO timestamps for capture and deadline.")
    if deadline_dt.tzinfo is None or captured_dt.tzinfo is None:
        raise ValueError("Snapshot timestamps must include an explicit timezone.")
    if captured_dt.astimezone(timezone.utc) >= deadline_dt.astimezone(timezone.utc):
        raise ValueError("This Gameweek deadline has passed; a pre-deadline snapshot cannot be created.")
    payload = {
        "schema": SCHEMA,
        "kind": "personal_fpl_decision",
        "captured_utc": captured,
        "deadline_utc": str(deadline_utc),
        "season": str(season),
        "gw": int(gw),
        "team_id": int(team_id),
        "source": "manager's current planning squad in the live app",
        "settings": {
            "bank": int(bank),
            "free_transfers": int(free_transfers),
            "strategy": str(strategy),
            "horizon": int(horizon),
            "allow_hits": bool(allow_hits),
            "max_transfers": int(max_transfers),
        },
        "squad": [{
            "id": int(p["id"]),
            "name": str(p.get("web_name") or p.get("name") or p["id"]),
            "position": int(p["element_type"]),
            "club": int(p["team"]),
            "selling_price": int(p.get("selling_price", p.get("now_cost", 0))),
            "purchase_price": int(p.get("purchase_price", p.get("selling_price", p.get("now_cost", 0)))),
        } for p in squad],
        "players": player_meta,
        # Optional, pre-deadline per-player minutes forecasts. Kept optional so
        # schema-1 snapshots created by earlier app versions remain readable.
        "minutes_forecasts": {
            str(int(week)): {str(int(pid)): round(float(value), 1)
                             for pid, value in forecasts.items()
                             if int(pid) in involved}
            for week, forecasts in (minutes_forecasts or {}).items()
            if isinstance(forecasts, dict)
        },
        "recommendation": {
            "action": str(advice.get("action", "")),
            "recommended_option": str(advice.get("recommended_option", "")),
            "first_moves": [{"out": int(m["out"]), "in": int(m["in"])}
                            for m in advice.get("first_moves", [])],
            "planned_net_xp": advice.get("planned_net_xp"),
            "roll_first_net_xp": advice.get("roll_first_net_xp"),
            "transfer_first_net_xp": advice.get("transfer_first_net_xp"),
            "decision_margin": advice.get("decision_margin"),
            "monte_carlo_status": (advice.get("monte_carlo") or {}).get("status"),
            "decision_version": advice.get("decision_version"),
        },
        "paths": frozen_paths,
        "risk_pairs": advice["decision_audit"].get("risk_pairs", []),
        "risk_status": advice["decision_audit"].get("risk_status"),
    }
    # Round-trip through strict JSON to reject NaN, infinities and non-JSON values.
    payload = json.loads(_canonical(payload).decode("utf-8"))
    payload["snapshot_sha256"] = hashlib.sha256(_canonical(payload)).hexdigest()
    return payload


def validate_snapshot(snapshot: dict) -> dict:
    """Verify schema, integrity hash, and essential personal decision structure."""
    if not isinstance(snapshot, dict) or snapshot.get("schema") != SCHEMA:
        raise ValueError("Unsupported personal decision snapshot schema.")
    if snapshot.get("kind") != "personal_fpl_decision":
        raise ValueError("This file is not a personal FPL decision snapshot.")
    try:
        deadline_dt = datetime.fromisoformat(str(snapshot["deadline_utc"]).replace("Z", "+00:00"))
        captured_dt = datetime.fromisoformat(str(snapshot["captured_utc"]).replace("Z", "+00:00"))
    except (KeyError, TypeError, ValueError):
        raise ValueError("Snapshot capture/deadline timestamps are missing or invalid.")
    if deadline_dt.tzinfo is None or captured_dt.tzinfo is None:
        raise ValueError("Snapshot timestamps must include an explicit timezone.")
    if captured_dt.astimezone(timezone.utc) >= deadline_dt.astimezone(timezone.utc):
        raise ValueError("Snapshot was not captured before its Gameweek deadline.")
    expected = snapshot.get("snapshot_sha256")
    payload = {k: v for k, v in snapshot.items() if k != "snapshot_sha256"}
    actual = hashlib.sha256(_canonical(payload)).hexdigest()
    if not expected or expected != actual:
        raise ValueError("Snapshot integrity check failed; the file may have been changed.")
    if len(snapshot.get("squad", [])) != 15:
        raise ValueError("Snapshot does not contain a complete 15-player squad.")
    if len({int(p["id"]) for p in snapshot["squad"]}) != 15:
        raise ValueError("Snapshot contains duplicate starting-squad players.")
    if not {"auto", "best_roll", "no_transfers"}.issubset(snapshot.get("paths", {})):
        raise ValueError("Snapshot is missing required comparison paths.")
    _validate_path_squads(
        snapshot["paths"], [int(p["id"]) for p in snapshot["squad"]],
        int(snapshot["settings"]["free_transfers"])
    )
    return snapshot
