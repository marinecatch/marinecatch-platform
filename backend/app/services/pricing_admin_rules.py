"""
Checks for pricing settings edited by an admin. Pure, no database.

Each policy row is either a traded row (MarineCatch buys and sells) or a
coordinated row (seller stock). Only the fields that belong to the row's
mode can be edited, and values must be sensible.
"""
from decimal import Decimal, InvalidOperation

TRADED_FIELDS = ("target_margin", "floor_margin", "min_contribution_per_kg_kes",
                 "loss_allowance_pct", "storage_days_default", "min_basket_kes")
COORDINATED_FIELDS = ("seller_commission", "buyer_fee", "min_fee_per_order_kes")

EDITABLE = {"traded": TRADED_FIELDS, "coordinated": COORDINATED_FIELDS}

# (lowest, highest) allowed, inclusive; highest None means no cap
LIMITS = {
    "target_margin": (Decimal("0"), Decimal("0.80")),
    "floor_margin": (Decimal("0"), Decimal("0.80")),
    "loss_allowance_pct": (Decimal("0"), Decimal("0.30")),
    "seller_commission": (Decimal("0"), Decimal("0.40")),
    "buyer_fee": (Decimal("0"), Decimal("0.20")),
    "min_contribution_per_kg_kes": (Decimal("0"), Decimal("5000")),
    "min_fee_per_order_kes": (Decimal("0"), Decimal("5000")),
    "min_basket_kes": (Decimal("0"), Decimal("1000000")),
    "storage_days_default": (Decimal("0"), Decimal("30")),
}


def _to_decimal(field, value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field} must be a number")


def validate_policy_update(mode, current, changes):
    """
    mode: 'traded' | 'coordinated' (logistics rows are not editable yet).
    current: dict of the row's present values.
    changes: dict of fields the admin wants to change; a value of None
             clears a field only where clearing makes sense.
    Returns {field: Decimal or int} to save. Raises ValueError with a
    message an admin can read.
    """
    allowed = EDITABLE.get(mode)
    if allowed is None:
        raise ValueError(f"The {mode} policy cannot be edited here yet")
    clean = {}
    for field, raw in changes.items():
        if field not in allowed:
            raise ValueError(f"{field} cannot be set on a {mode} policy")
        if raw is None or raw == "":
            if field in ("min_fee_per_order_kes", "min_basket_kes"):
                clean[field] = None
                continue
            raise ValueError(f"{field} cannot be empty")
        value = _to_decimal(field, raw)
        low, high = LIMITS[field]
        if value < low or (high is not None and value > high):
            raise ValueError(f"{field} must be between {low} and {high}")
        if field == "storage_days_default":
            if value != value.to_integral_value():
                raise ValueError("storage_days_default must be a whole number")
            value = int(value)
        clean[field] = value

    merged = dict(current)
    merged.update(clean)
    if mode == "traded":
        target, floor = merged.get("target_margin"), merged.get("floor_margin")
        if target is not None and floor is not None and Decimal(str(floor)) > Decimal(str(target)):
            raise ValueError("The floor margin cannot be higher than the target margin")
    return clean