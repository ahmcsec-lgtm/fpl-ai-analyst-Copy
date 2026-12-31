"""Helpers for choosing permanent FPL squads around Free Hit Gameweeks."""
from __future__ import annotations


def free_hit_gameweeks(history: dict) -> set[int]:
    """Return Gameweeks recorded as Free Hit in the manager's public history."""
    if not isinstance(history, dict):
        return set()
    result = set()
    for chip in history.get("chips", []) or []:
        if not isinstance(chip, dict) or chip.get("event") is None:
            continue
        name = str(chip.get("name", "")).strip().lower().replace("_", "").replace(" ", "")
        if name in {"freehit", "freehitchip"}:
            try:
                result.add(int(chip["event"]))
            except (TypeError, ValueError):
                continue
    return result


def permanent_squad_gameweeks(eligible_gameweeks: list[int],
                              history: dict) -> list[int]:
    """Newest-first eligible snapshots, excluding Free Hit temporary squads.

    Wildcard snapshots are intentionally retained because Wildcard transfers
    permanently change the manager's squad.
    """
    freehits = free_hit_gameweeks(history)
    return sorted(
        {int(gw) for gw in eligible_gameweeks if int(gw) not in freehits},
        reverse=True,
    )


def same_player_ids(left: set[int], right: set[int]) -> bool:
    """Compare squad identity without depending on ordering or price fields."""
    return len(left) == 15 and len(right) == 15 and left == right
