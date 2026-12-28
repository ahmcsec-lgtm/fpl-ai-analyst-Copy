"""Offline tests for rolling FPL budget accounting."""
import importlib.util
from pathlib import Path

path = Path(__file__).with_name("rolling_budget.py")
spec = importlib.util.spec_from_file_location("rolling_budget", str(path))
budget = importlib.util.module_from_spec(spec)
spec.loader.exec_module(budget)

# FPL half-profit rule rounds down to the nearest £0.1m; losses pass through.
assert budget.fpl_selling_price(75, 78) == 76
assert budget.fpl_selling_price(75, 79) == 77
assert budget.fpl_selling_price(75, 74) == 74
assert budget.fpl_selling_price(75, 75) == 75

squad = [
    {"id": i, "now_cost": 75, "purchase_price": 70,
     "selling_price": 72, "_ajk_selling_price_verified": True}
    for i in range(1, 16)
]
snapshot = budget.rolling_budget_snapshot(squad, 5)
assert snapshot["bank"] == 5
assert snapshot["market_value"] == 1125
assert snapshot["selling_value"] == 1080
assert snapshot["liquidation_value"] == 1085
assert snapshot["exact_selling_values"]
assert snapshot["verified_players"] == 15

# A hypothetical +£0.2m market move only realises half the gain on sale.
scenario = budget.future_liquidation_scenarios(squad, 5, {1: 2})
assert scenario["players"][0]["future_selling_price"] == 71
assert scenario["players"][1]["future_selling_price"] == 72
assert scenario["liquidation_value"] == 1079

# Unverified public imports derive a transparent estimated sale value.
public = [{"id": i, "now_cost": 78, "purchase_price": 75} for i in range(1, 16)]
public_snapshot = budget.rolling_budget_snapshot(public, 0)
assert not public_snapshot["exact_selling_values"]
assert public_snapshot["selling_value"] == 15 * 76

for invalid in (-1,):
    try:
        budget.fpl_selling_price(75, invalid)
    except ValueError:
        pass
    else:
        raise AssertionError("Negative prices must be rejected")

print("PASS: FPL sale-price rounding, verified ledger, market/sale distinction, stress scenarios, and estimated fallback")
