"""Single source of truth for FPL cash and squad-price reconciliation.

All money values are integer tenths of £m. This module does not predict prices
or change player projections; it validates cash arithmetic and labels evidence.
"""
from __future__ import annotations


def _tenths(value, label: str) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{label} must be an integer number of £0.1m units.") from exc
    if number < 0:
        raise ValueError(f"{label} cannot be negative.")
    return number


def fpl_selling_price(purchase_price: int, market_price: int) -> int:
    """FPL sale value: half profit rounded down; full loss passed through."""
    purchase = _tenths(purchase_price, "Purchase price")
    market = _tenths(market_price, "Market price")
    return market if market <= purchase else purchase + (market - purchase) // 2


def sale_price_for_transfer(player: dict) -> int:
    """Use the actual sale proceeds carried by the squad; never replace them silently."""
    market = _tenths(player.get("now_cost", 0), "Market price")
    raw = player.get("selling_price")
    if bool(player.get("_ajk_selling_price_verified")) and raw is not None:
        sale = _tenths(raw, "Selling price")
    else:
        purchase = _tenths(player.get("purchase_price", market), "Purchase price")
        sale = fpl_selling_price(purchase, market)
    if sale > market:
        raise ValueError("Selling price cannot exceed the current market price.")
    return sale


def squad_budget_snapshot(squad: list[dict], bank_tenths: int,
                          source: str = "app squad") -> dict:
    """Reconcile bank + sale proceeds for the current 15-player squad."""
    bank = _tenths(bank_tenths, "Bank")
    if len(squad) != 15:
        raise ValueError("Budget reconciliation requires exactly 15 squad players.")
    ids = [int(p["id"]) for p in squad]
    if len(set(ids)) != 15:
        raise ValueError("Budget reconciliation found duplicate player IDs.")
    rows = []
    for player in squad:
        market = _tenths(player.get("now_cost", 0), "Market price")
        purchase_raw = player.get("purchase_price", market)
        purchase = _tenths(purchase_raw, "Purchase price")
        sale = sale_price_for_transfer(player)
        rows.append({
            "player_id": int(player["id"]),
            "purchase_price": purchase,
            "market_price": market,
            "selling_price": sale,
            "verified": bool(player.get("_ajk_selling_price_verified")) and player.get("selling_price") is not None,
        })
    sale_total = sum(row["selling_price"] for row in rows)
    market_total = sum(row["market_price"] for row in rows)
    verified = sum(row["verified"] for row in rows)
    return {
        "source": str(source),
        "bank": bank,
        "selling_value": sale_total,
        "market_value": market_total,
        "total_available": bank + sale_total,
        # Free Hit temporarily values the squad at current market prices because
        # the original squad is restored after the Gameweek.
        "free_hit_total_available": bank + market_total,
        "verified_players": verified,
        "exact_selling_values": verified == 15,
        "evidence": "verified_private" if verified == 15 else ("partial_private" if verified else "estimated_or_public"),
        "players": rows,
    }


def transfer_budget(bank_tenths: int, outgoing_player: dict) -> dict:
    """Cash available for one replacement before paying for the incoming player."""
    bank = _tenths(bank_tenths, "Bank")
    sale = sale_price_for_transfer(outgoing_player)
    return {"bank_before": bank, "outgoing_selling_price": sale,
            "available_for_incoming": bank + sale}


def apply_transfer_cash(bank_tenths: int, outgoing_player: dict,
                        incoming_player: dict) -> int:
    """Apply one transfer and reject a negative bank."""
    available = transfer_budget(bank_tenths, outgoing_player)["available_for_incoming"]
    purchase = _tenths(incoming_player.get("now_cost", 0), "Incoming price")
    remaining = available - purchase
    if remaining < 0:
        raise ValueError("Transfer is unaffordable: incoming price exceeds bank plus selling value.")
    return remaining


def validate_squad_cost(squad: list[dict], budget_tenths: int,
                        reported_spent: int | None = None,
                        reported_bank: int | None = None) -> dict:
    """Validate a generated 15-player squad against the exact budget supplied."""
    budget = _tenths(budget_tenths, "Squad budget")
    if len(squad) != 15 or len({int(p["id"]) for p in squad}) != 15:
        raise ValueError("Generated squad must contain 15 unique players.")
    spent = sum(_tenths(p.get("now_cost", 0), "Player market price") for p in squad)
    remaining = budget - spent
    if remaining < 0:
        raise ValueError("Generated squad exceeds the supplied budget.")
    if reported_spent is not None and _tenths(reported_spent, "Reported spend") != spent:
        raise ValueError("Optimiser spend does not reconcile with the selected players.")
    if reported_bank is not None and _tenths(reported_bank, "Reported bank") != remaining:
        raise ValueError("Optimiser bank does not reconcile with budget minus squad cost.")
    return {"budget": budget, "spent": spent, "bank": remaining,
            "reconciles": budget == spent + remaining}
