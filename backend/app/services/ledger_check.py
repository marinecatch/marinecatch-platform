"""
Compare what the ledger should hold for an order with what it holds. Pure.

expected: {basis: (amount, [(payment_id, part), ...])}  from plan_order_ledger
actual:   {basis: {"amount": Decimal, "status": str, "allocated": Decimal}}
Returns a list of (basis, code, message). Codes ending in _repairable are
fixed by running sync_order_ledger again; the others need a person.
"""
from decimal import Decimal

from app.services.settlement_rules import money, obligation_status


def compare_order(order_status, expected, actual):
    issues = []
    status = getattr(order_status, "value", order_status)

    if status in ("cancelled", "refunded"):
        for basis, a in actual.items():
            if a["status"] == "open":
                issues.append((basis, "open_on_cancelled_repairable",
                               f"{basis} is still open on a {status} order"))
        return issues

    for basis, (amount, parts) in expected.items():
        a = actual.get(basis)
        if not a:
            issues.append((basis, "missing_repairable", f"{basis} obligation is missing"))
            continue
        if money(a["amount"]) != money(amount):
            issues.append((basis, "amount_differs",
                           f"{basis} is {money(a['amount'])}, order says {money(amount)}"))
        want = sum((money(p) for _, p in parts), Decimal("0"))
        have = money(a["allocated"])
        if have < want:
            issues.append((basis, "allocation_missing_repairable",
                           f"{basis} has {have} allocated, payments show {want}"))
        elif have > want:
            issues.append((basis, "over_allocated",
                           f"{basis} has {have} allocated but only {want} was paid"))
        if a["status"] != obligation_status(money(a["amount"]), have):
            issues.append((basis, "status_wrong_repairable",
                           f"{basis} status is {a['status']} but {have} of {money(a['amount'])} is allocated"))
    return issues


def repairable(issues):
    return [i for i in issues if i[1].endswith("_repairable")]


def lot_reserved_drift(lots, expected):
    """
    lots: objects with id and reserved_kg. expected: {lot_id: kg}.
    Returns [(lot_id, reserved, expected)] where they differ.
    """
    out = []
    for lot in lots:
        want = round(float(expected.get(lot.id, 0.0)), 6)
        have = round(float(lot.reserved_kg or 0.0), 6)
        if abs(have - want) > 1e-6:
            out.append((lot.id, have, want))
    return out
