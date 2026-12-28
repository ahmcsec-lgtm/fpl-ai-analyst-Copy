"""Rolling FPL budget accounting.

All prices are integer tenths of £m. Current imported selling prices remain
authoritative; this module calculates hypothetical future sale values only.
Price scenarios are sensitivities, never price-rise predictions.
"""
from __future__ import annotations

from budget_reconciliation import fpl_selling_price


def fpl_selling_price(purchase_price: int, market_price: int) -> int:
    """FPL sale value: half profit rounded down; full loss passed to manager."""
    purchase = int(purchase_price)
    market = int(market_price)
    if purchase < 0 or market < 0:
        raise ValueError("Player prices cannot be negative.")
    if market <= purchase:
        return market
    return purchase + (market - purchase) // 2


def player_price_ledger(player: dict) -> dict:
    """Return distinct purchase, market and verified-current-sale values."""
    market = int(player.get("now_cost", 0))
    purchase = int(player.get("purchase_price", market))
    verified = bool(player.get("_ajk_selling_price_verified"))
    imported_sale = player.get("selling_price")
    sale = int(imported_sale) if verified and imported_sale is not None else fpl_selling_price(purchase, market)
    if min(market, purchase, sale) < 0:
        raise ValueError("Player prices cannot be negative.")
    return {
        "player_id": int(player["id"]),
        "purchase_price": purchase,
        "market_price": market,
        "current_selling_price": sale,
        "verified": verified,
        "purchase_price_verified": bool(player.get("_ajk_purchase_price_verified")),
        "unrealised_value": market - purchase,
        "locked_value": sale - purchase,
    }


def rolling_budget_snapshot(squad: list[dict], bank_tenths: int) -> dict:
    """Summarise bank and liquidation value without conflating them."""
    if len(squad) != 15:
        raise ValueError("A complete 15-player squad is required.")
    bank = int(bank_tenths)
    if bank < 0:
        raise ValueError("Bank cannot be negative.")
    ledger = [player_price_ledger(player) for player in squad]
    market_value = sum(row["market_price"] for row in ledger)
    sale_value = sum(row["current_selling_price"] for row in ledger)
    verified_count = sum(row["verified"] for row in ledger)
    return {
        "bank": bank,
        "market_value": market_value,
        "selling_value": sale_value,
        "liquidation_value": bank + sale_value,
        "squad_profit": sum(row["market_price"] - row["purchase_price"] for row in ledger),
        "locked_profit": sum(row["locked_value"] for row in ledger),
        "verified_players": verified_count,
        "exact_selling_values": verified_count == 15,
        "players": ledger,
    }


def future_liquidation_scenarios(squad: list[dict], bank_tenths: int,
                                 market_price_changes: dict[int, int] | None = None) -> dict:
    """Calculate transparent future-price sensitivity, not a forecast.

    market_price_changes maps player ID to a hypothetical change in tenths.
    Current FPL-imported selling prices are used for the present snapshot;
    future sale values are recalculated from purchase price and stressed price.
    """
    changes = {int(pid): int(delta) for pid, delta in (market_price_changes or {}).items()}
    bank = int(bank_tenths)
    rows = []
    for player in squad:
        pid = int(player["id"])
        market = int(player.get("now_cost", 0)) + changes.get(pid, 0)
        if market < 0:
            raise ValueError("A scenario cannot produce a negative player price.")
        purchase = int(player.get("purchase_price", player.get("now_cost", 0)))
        rows.append({
            "player_id": pid,
            "market_price": market,
            "future_selling_price": fpl_selling_price(purchase, market),
            "purchase_price_verified": bool(player.get("_ajk_purchase_price_verified")),
        })
    sale_value = sum(row["future_selling_price"] for row in rows)
    return {
        "bank": bank,
        "selling_value": sale_value,
        "liquidation_value": bank + sale_value,
        "market_price_changes": changes,
        "players": rows,
    }
