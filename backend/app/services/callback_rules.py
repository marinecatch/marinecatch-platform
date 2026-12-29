"""
Decide what an M-Pesa STK callback is allowed to do. Pure: no database.

A successful Safaricom callback only says money moved. It does not mean the
order is paid. We confirm orders only when the money matches what we asked
for, on a checkout that is still waiting for it, and has not been seen before.
Everything else is quarantined for a person to look at.
"""
from decimal import Decimal, InvalidOperation

APPLY = "apply"
DUPLICATE = "duplicate"
QUARANTINE = "quarantine"
FAILED_RESULT = "failed_result"

# attempt states that may still receive money
_ATTEMPT_WAITING = ("stk_initiated", "awaiting_payment")
_TXN_WAITING = ("pending", "processing")


def parse_amount(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError):
        return None


def decide(result_code, receipt, paid_amount, expected_amount, receipt_seen,
           attempt_status, txn_statuses, order_statuses):
    """
    attempt_status: the checkout attempt's state, or None for an older checkout
                    made without one (single orders), or "none" if nothing matched.
    Returns (decision, reason).
    """
    if attempt_status == "none":
        if result_code == 0:
            return QUARANTINE, "No payment record matches this checkout ID"
        return FAILED_RESULT, None

    if result_code != 0:
        return FAILED_RESULT, None

    if receipt_seen:
        return DUPLICATE, None
    if not receipt:
        return QUARANTINE, "Successful callback had no M-Pesa receipt number"

    paid = parse_amount(paid_amount)
    if paid is None:
        return QUARANTINE, "Callback had no readable amount"

    if attempt_status is not None:
        if attempt_status == "paid":
            return QUARANTINE, f"Second payment of KES {paid} for a checkout that is already paid"
        if attempt_status not in _ATTEMPT_WAITING:
            return QUARANTINE, (f"Payment of KES {paid} arrived when the checkout was "
                                f"'{attempt_status}'; stock may already be released")
    else:
        if any(s not in _TXN_WAITING for s in txn_statuses):
            return QUARANTINE, f"Payment of KES {paid} arrived for a payment that is no longer waiting"

    if any(s not in ("pending_payment", "payment_failed") for s in order_statuses):
        return QUARANTINE, f"Payment of KES {paid} arrived but an order is no longer awaiting payment"

    expected = Decimal(int(expected_amount))
    if paid < expected:
        return QUARANTINE, f"Underpaid: received KES {paid}, expected KES {expected}"
    if paid > expected:
        return QUARANTINE, f"Overpaid: received KES {paid}, expected KES {expected}"
    return APPLY, None
