"""
How a lot looks to its owner: is it actually on sale, and what to call it.

A withdrawn lot keeps lot_status "available" and only has visibility
"private", so the status alone said "available" for stock buyers could not
see. These helpers turn status, visibility and stock into one clear answer.
"""

FINISHED = {"sold", "delivered", "completed", "spoiled", "expired", "rejected"}


def _v(x):
    return getattr(x, "value", x)


def is_finished(lot) -> bool:
    """Sold, closed or spoiled, or nothing left and nothing held for an order."""
    if _v(lot.lot_status) in FINISHED:
        return True
    return float(lot.available_kg or 0) <= 0 and float(lot.reserved_kg or 0) <= 0


def is_listed(lot) -> bool:
    """True only when a buyer can see and buy it right now."""
    return (
        bool(getattr(lot, "is_active", True))
        and _v(lot.lot_status) in ("available", "partially_sold")
        and (getattr(lot, "visibility", "public") or "public") != "private"
        and float(lot.available_kg or 0) > 0
    )


def display_status(lot) -> str:
    """The status to show the owner: 'withdrawn' beats 'available'."""
    status = _v(lot.lot_status)
    if status in FINISHED:
        return status
    if (getattr(lot, "visibility", "public") or "public") == "private":
        return "withdrawn"
    if not getattr(lot, "is_active", True):
        return "inactive"
    if float(lot.available_kg or 0) <= 0 and float(lot.reserved_kg or 0) <= 0:
        return "sold"
    return status
