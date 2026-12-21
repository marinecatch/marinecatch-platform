"""
Settlement rules: who is owed for a sale.

Ownership (who bears the risk) and financing (cash or credit purchase)
are separate questions. A lot MarineCatch bought on credit is still
MarineCatch-owned; the unpaid purchase is a payable created at intake,
not a payout created when the fish is sold.
"""
from decimal import Decimal, ROUND_HALF_UP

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

# ── LEDGER PLAN ───────────────────────────────────────────────────

CENT = Decimal("0.01")


def money(v):
    return Decimal(str(v or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def obligation_status(amount, allocated):
    if allocated >= amount:
        return "paid"
    return "partially_paid" if allocated > 0 else "open"


def _allocate(amount, offers):
    """Spread (payment_id, value) offers over a debt, never past its amount."""
    out, left = [], amount
    for payment_id, value in offers:
        part = min(money(value), left)
        if part > 0:
            out.append((payment_id, part))
            left -= part
    return out


def plan_order_ledger(order_status, total_kes, net_to_seller_kes,
                      ownership_type, payments):
    """
    What the ledger should hold for one order.

    payments: inbound rows with id, payment_status, payout_status,
    total_amount and supplier_amount.
    Returns {basis: (amount, [(payment_id, allocated), ...])}.
    """
    if _value(order_status) in ("cancelled", "refunded"):
        return {}

    paid = [p for p in payments if _value(p.payment_status) == "paid"]
    total = money(total_kes)
    received = sum((money(p.total_amount) for p in paid), Decimal("0"))
    delivered = _value(order_status) in ("delivered", "completed")
    plan = {}

    # Buyer's debt: appears on delivery, or earlier if they have paid
    if total > 0 and (delivered or received > 0):
        plan["sale"] = (total, _allocate(total, [(p.id, p.total_amount) for p in paid]))

    # Supplier's share: owed only once the buyer has paid in full
    share = money(split_sale(ownership_type, total_kes, net_to_seller_kes, 0)[0])
    if total > 0 and received >= total and share > 0:
        sent = [(p.id, p.supplier_amount) for p in paid
                if _value(p.payout_status) == "paid"]
        plan["supplier_share"] = (share, _allocate(share, sent))

    return plan



# ── STOCK PURCHASES AND SETTLEMENT AMOUNTS ────────────────────────

# Terms on a MarineCatch purchase of stock. "paid" = cash handed over at
# purchase, so there is no debt to record.
PURCHASE_TERMS = {
    "paid": None, "immediate": 0,
    "net_3": 3, "net_7": 7, "net_14": 14, "net_30": 30,
}


def purchase_due_days(terms):
    """Days until the purchase is due; None if it was paid at purchase."""
    if terms not in PURCHASE_TERMS:
        raise ValueError(
            "Invalid purchase_terms. Use one of: " + ", ".join(PURCHASE_TERMS))
    return PURCHASE_TERMS[terms]


def check_settlement_amount(amount, outstanding):
    """A payment must be positive and never more than is still owed."""
    value = money(amount)
    if value <= 0:
        raise ValueError("Amount must be greater than 0")
    if value > money(outstanding):
        raise ValueError("Amount is more than is outstanding")
    return value

# ── LEGACY RECORDS AND DISPLAY ────────────────────────────────────

def legacy_outstanding(total, paid):
    """What is still unpaid on an old hand-entered record; None if nothing."""
    left = money(total) - money(paid)
    return left if left > 0 else None


def terms_label(days):
    """Payment terms as shown on screens: immediate, net_7, ..."""
    if days is None:
        return None
    return "immediate" if days <= 0 else f"net_{days}"

# ── CREDIT AND TRUST SCORING ──────────────────────────────────────

KRA_PROMPT_THRESHOLD = 500000.0   # KES sold before we ask for a KRA PIN
OPEN_STATUSES = ("open", "partially_paid")


def _day(value):
    return value.date() if hasattr(value, "date") else value


def paid_on_time(paid_at, due):
    """Paid on or before the due day. Missing dates count as on time."""
    if paid_at is None or due is None:
        return True
    return _day(paid_at) <= _day(due)


def is_overdue(due, today, status):
    """Still unpaid and the due day has passed."""
    return status in OPEN_STATUSES and due is not None and _day(due) < today


def credit_assessment(entries):
    """
    Rate a buyer from their receivables. Each entry is a dict with
    settled, on_time, overdue (all bool) and outstanding (Decimal).
    Only debts already due (paid, or overdue) count toward the rate,
    so a fresh invoice that is not due yet does not hurt the buyer.
    """
    due_items = [e for e in entries if e["settled"] or e["overdue"]]
    on_time = sum(1 for e in due_items if e["settled"] and e["on_time"])
    overdue = sum(1 for e in entries if e["overdue"])
    rate = on_time / len(due_items) if due_items else 0.0

    if len(due_items) < 2:
        score = "unrated"
    elif overdue > 2 or rate < 0.5:
        score = "high_risk"
    elif overdue > 0 or rate < 0.8:
        score = "medium_risk"
    else:
        score = "low_risk"

    outstanding = sum((e["outstanding"] for e in entries if not e["settled"]),
                      Decimal("0"))
    return {
        "score":        score,
        "on_time_rate": round(rate * 100, 1),
        "orders":       len(entries),
        "outstanding":  float(round(outstanding, 0)),
    }


def kra_prompt_due(before_kes, after_kes, kra_verified,
                   threshold=KRA_PROMPT_THRESHOLD):
    """True once, when total sales cross the threshold without a KRA PIN."""
    return (not kra_verified
            and (before_kes or 0) < threshold <= (after_kes or 0))
