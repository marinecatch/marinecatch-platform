"""
Order status moves and the stock hold that goes with them. Pure: no database.

An order holds stock (reserved_kg on its lot) from the moment it is placed.
The hold ends exactly once, and only one of two ways:
  - released  (the order was cancelled: the kg go back to available)
  - deducted  (the fish was delivered: the kg leave the lot for good)
Order.stock_settled_at records that it has ended, so a repeat request,
a second worker or a later status change cannot do it again.
"""
from datetime import datetime, timezone

TRANSITIONS = {
    "pending_payment": ("confirmed", "cancelled", "payment_failed"),
    "paid":            ("confirmed", "cancelled"),
    "confirmed":       ("preparing", "cancelled"),
    "preparing":       ("dispatched", "cancelled"),
    "dispatched":      ("delivered",),
    "delivered":       ("completed", "refunded"),
    "payment_failed":  ("cancelled", "pending_payment"),
}

# statuses in which an order still has fish held for it
HOLDING = ("pending_payment", "paid", "confirmed", "preparing", "dispatched", "payment_failed")
# statuses in which cancelling is allowed (nothing has left the cold room)
CANCELLABLE = ("pending_payment", "paid", "confirmed", "preparing", "payment_failed")


def _v(x):
    return getattr(x, "value", x)


def allowed_next(status):
    return TRANSITIONS.get(_v(status), ())


def can_move(current, new):
    return _v(new) in allowed_next(current)


def can_cancel(status):
    return _v(status) in CANCELLABLE


def end_hold(order, deduct, release_fn, deduct_fn, now=None):
    """
    End an order's stock hold once. deduct=True when the fish was delivered,
    False when the order was cancelled. Returns True if it did anything.
    release_fn / deduct_fn take (lot_id, quantity_kg).
    """
    if getattr(order, "stock_settled_at", None) is not None:
        return False
    if order.lot_id and order.quantity_kg:
        (deduct_fn if deduct else release_fn)(order.lot_id, order.quantity_kg)
    order.stock_settled_at = now or datetime.now(timezone.utc)
    return True


def apply_status_stock(order, new_status, release_fn, deduct_fn, now=None):
    """The stock effect of moving an order to new_status. Delivered deducts, cancelled releases."""
    new = _v(new_status)
    if new == "delivered":
        return end_hold(order, True, release_fn, deduct_fn, now)
    if new == "cancelled":
        return end_hold(order, False, release_fn, deduct_fn, now)
    return False


def expected_reserved(orders):
    """{lot_id: kg} that lots should have reserved: unsettled orders that still hold fish."""
    out = {}
    for o in orders:
        if _v(o.status) in HOLDING and getattr(o, "stock_settled_at", None) is None and o.lot_id:
            out[o.lot_id] = round(out.get(o.lot_id, 0.0) + float(o.quantity_kg or 0), 6)
    return out


def tracking_payment_status(order_status, sale_obligation_status, paid_total, order_total):
    """
    What the public tracking page shows as payment status.
    Reads the ledger (the sale obligation) when there is one, otherwise the
    money actually received.
    """
    if _v(order_status) in ("cancelled", "refunded"):
        return _v(order_status)
    if sale_obligation_status in ("paid", "partially_paid"):
        return sale_obligation_status
    if sale_obligation_status == "open":
        paid_total = paid_total or 0
        if paid_total > 0:
            return "partially_paid"
        return "awaiting_payment"
    paid_total = paid_total or 0
    if order_total and paid_total >= order_total:
        return "paid"
    if paid_total > 0:
        return "partially_paid"
    return "awaiting_payment"
