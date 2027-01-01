"""
When may a buyer pay on delivery? Pure rule plus the buyer-facing wording.

The owner's rule: small orders can be paid in cash on delivery; big orders are
paid up front (a deposit or full payment). The cut-off and the deposit share are
settings, so they can be changed without touching code:

    POD_MAX_KES          orders up to this total may pay on delivery   (default 10,000)
    DEPOSIT_PERCENT      share asked up front on large or specially sourced
                         orders, agreed by the team before dispatch    (default 50)

Buyers MarineCatch has approved for credit (payment terms above 0 days, or the
prepayment flag switched off) are not held to the cut-off.
"""

DEFAULT_POD_MAX_KES = 10000
DEFAULT_DEPOSIT_PERCENT = 50


def get_limits():
    """(pod_max_kes, deposit_percent) from settings, falling back to the defaults."""
    try:
        from app.config import settings
        return (int(getattr(settings, "POD_MAX_KES", DEFAULT_POD_MAX_KES)),
                int(getattr(settings, "DEPOSIT_PERCENT", DEFAULT_DEPOSIT_PERCENT)))
    except Exception:
        return DEFAULT_POD_MAX_KES, DEFAULT_DEPOSIT_PERCENT


def payment_options(total_kes, requires_prepayment, payment_terms_days, pod_max_kes=None):
    """
    What this buyer may choose at checkout for a basket worth total_kes.
    Returns {"pay_now": True, "pay_on_delivery": bool, "reason": str or None, "pod_max_kes": int}.
    """
    limit = get_limits()[0] if pod_max_kes is None else pod_max_kes
    approved = (payment_terms_days or 0) > 0 or requires_prepayment is False
    if approved or (total_kes or 0) <= limit:
        return {"pay_now": True, "pay_on_delivery": True, "reason": None, "pod_max_kes": limit}
    return {
        "pay_now": True,
        "pay_on_delivery": False,
        "reason": (f"Orders above KES {limit:,} are paid up front by M-Pesa. "
                   f"Pay on delivery is available for orders up to KES {limit:,}."),
        "pod_max_kes": limit,
    }


def faq_payment_text():
    limit, pct = get_limits()
    return (
        "💳 *Payment*\n\n"
        "We take payment by M-Pesa.\n\n"
        f"• Orders up to KES {limit:,} can be paid on delivery.\n"
        f"• Larger orders are paid up front, in full, when you check out.\n"
        f"• For specially sourced orders and very large orders, our team may "
        f"ask for a {pct}% deposit before we buy or dispatch, with the balance "
        "settled before delivery. We tell you the exact amount before you pay.\n\n"
        "We only confirm an order as paid once the payment has actually "
        "reached us."
    )


def prepayment_required(total_kes, requires_prepayment, payment_terms_days):
    """True when this buyer may not pay on delivery for an order of this size."""
    return not payment_options(total_kes, requires_prepayment, payment_terms_days)["pay_on_delivery"]


def order_terms_text(total_kes, requires_prepayment, payment_terms_days):
    """One or two lines telling the buyer how this order is paid."""
    if prepayment_required(total_kes, requires_prepayment, payment_terms_days):
        limit = get_limits()[0]
        return (f"This order is above KES {limit:,}, so it is paid up front by M-Pesa. "
                "Our team will send you the payment request.")
    if (payment_terms_days or 0) > 0:
        return "Our team will contact you to arrange delivery on your agreed payment terms."
    return "You can pay on delivery. Our team will contact you to arrange delivery."


def confirm_gate(current_status, total_kes, requires_prepayment, payment_terms_days,
                 override_reason=None):
    """
    Staff are about to confirm an order that has not been paid. If it is above
    the pay-on-delivery limit for this buyer, an up-front payment (or a deposit
    agreed with the buyer) must be on record first. Returns None when the move
    is fine, otherwise the message to show staff. A written reason lets staff
    go ahead, for example "50% deposit received, M-Pesa ref XYZ".
    """
    status = getattr(current_status, "value", current_status)
    if status != "pending_payment":
        return None
    if not prepayment_required(total_kes, requires_prepayment, payment_terms_days):
        return None
    if override_reason and override_reason.strip():
        return None
    limit = get_limits()[0]
    return (f"PREPAYMENT_REQUIRED: this order is above KES {limit:,} and is not paid. "
            "Record the payment or agreed deposit first, or give the reason for "
            "confirming without full payment.")
