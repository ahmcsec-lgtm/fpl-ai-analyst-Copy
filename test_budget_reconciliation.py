"""Regression tests for shared FPL budget reconciliation."""
from budget_reconciliation import (
    fpl_selling_price, sale_price_for_transfer, squad_budget_snapshot,
    transfer_budget, apply_transfer_cash, validate_squad_cost,
)

assert fpl_selling_price(75, 78) == 76
assert fpl_selling_price(75, 79) == 77
assert fpl_selling_price(75, 74) == 74

squad = [
    {"id": i, "now_cost": 80, "purchase_price": 75,
     "selling_price": 77, "_ajk_selling_price_verified": True}
    for i in range(1, 16)
]
snapshot = squad_budget_snapshot(squad, 5, "private FPL")
assert snapshot["bank"] == 5
assert snapshot["selling_value"] == 15 * 77
assert snapshot["market_value"] == 15 * 80
assert snapshot["total_available"] == 15 * 77 + 5
assert snapshot["free_hit_total_available"] == 15 * 80 + 5
assert snapshot["exact_selling_values"] and snapshot["verified_players"] == 15
assert snapshot["evidence"] == "verified_private"

partial = [dict(p, _ajk_selling_price_verified=False) for p in squad]
partial_snapshot = squad_budget_snapshot(partial, 5)
assert not partial_snapshot["exact_selling_values"]
assert partial_snapshot["selling_value"] == 15 * 77
assert partial_snapshot["evidence"] == "estimated_or_public"
# Unverified raw selling_price must not override the purchase/market estimate.
assert sale_price_for_transfer({
    "id": 99, "now_cost": 80, "purchase_price": 75,
    "selling_price": 70, "_ajk_selling_price_verified": False,
}) == 77

outgoing = {"id": 1, "now_cost": 80, "purchase_price": 75,
            "selling_price": 77, "_ajk_selling_price_verified": True}
incoming = {"id": 16, "now_cost": 82}
assert transfer_budget(5, outgoing)["available_for_incoming"] == 82
assert apply_transfer_cash(5, outgoing, incoming) == 0
try:
    apply_transfer_cash(4, outgoing, incoming)
except ValueError:
    pass
else:
    raise AssertionError("Unaffordable transfer must be rejected")

generated = [{"id": i, "now_cost": 70} for i in range(1, 16)]
audit = validate_squad_cost(generated, 1080, reported_spent=1050, reported_bank=30)
assert audit == {"budget": 1080, "spent": 1050, "bank": 30, "reconciles": True}
for bad in (
    lambda: sale_price_for_transfer({"id": 99, "now_cost": 80, "selling_price": 81,
                                     "_ajk_selling_price_verified": True}),
    lambda: squad_budget_snapshot(squad[:-1], 5),
    lambda: squad_budget_snapshot(squad + [squad[0]], 5),
    lambda: validate_squad_cost(generated, 1000),
    lambda: validate_squad_cost(generated, 1080, reported_bank=29),
):
    try:
        bad()
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid budget state must fail closed")

assert snapshot["total_available"] == 1160
assert snapshot["free_hit_total_available"] == 1205
assert transfer_budget(5, outgoing)["available_for_incoming"] == 82

print("PASS: selling-value transfer/Wildcard budget and market-value Free Hit budget reconcile independently")
