"""
Settlement rules: who is owed for a sale.

Ownership (who bears the risk) and financing (cash or credit purchase)
are separate questions. A lot MarineCatch bought on credit is still
MarineCatch-owned; the unpaid purchase is a payable created at intake,
not a payout created when the fish is sold.
"""

# MarineCatch already bought these lots, so no share of the sale is owed
BOUGHT_BY_MARINECATCH = ("marinecatch_owned", "contract_reserved")


def _value(v):
    return getattr(v, "value", v)


def split_sale(ownership_type, total_kes, net_to_seller_kes, commission_kes):
    """Return (supplier_amount, marinecatch_amount) for one sale."""
    if _value(ownership_type) in BOUGHT_BY_MARINECATCH:
        return 0.0, total_kes
    return net_to_seller_kes, commission_kes


def may_queue_payout(supplier_amount, payout_status, order_status):
    """A payout already sent or in flight must never be reset."""
    if _value(order_status) == "cancelled":
        return False
    if _value(payout_status) in ("paid", "processing", "on_hold"):
        return False
    return (supplier_amount or 0) > 0


def may_confirm_order(order_status):
    """A payment advances an unpaid order; it never rewinds a later one."""
    return _value(order_status) in ("pending_payment", "payment_failed")