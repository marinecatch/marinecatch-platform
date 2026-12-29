"""
Rules for supplier payouts (M-Pesa B2C). Pure: no database, no Safaricom.

Sending money cannot be undone, and a timeout does not tell us whether the
money went. So an attempt we cannot judge is UNKNOWN, never FAILED, and an
UNKNOWN attempt blocks any new payout until a person has checked the M-Pesa
statement and resolved it. Every try is its own row, so history is kept.
"""
from decimal import Decimal, InvalidOperation

PENDING = "pending"
SUBMITTED = "submitted"
SUCCESS = "success"
FAILED = "failed"
UNKNOWN = "unknown"
RECON = "reconciliation_required"

STATES = (PENDING, SUBMITTED, SUCCESS, FAILED, UNKNOWN, RECON)
IN_FLIGHT = (PENDING, SUBMITTED, UNKNOWN, RECON)

ALLOWED = {
    PENDING:   {SUBMITTED, FAILED, UNKNOWN},
    SUBMITTED: {SUCCESS, FAILED, UNKNOWN, RECON},
    UNKNOWN:   {SUCCESS, FAILED, RECON},
    RECON:     {SUCCESS, FAILED},
    FAILED:    {RECON},          # a success arrives after we recorded a failure
    SUCCESS:   set(),
}

# callback decisions
APPLY_SUCCESS = "apply_success"
APPLY_FAILURE = "apply_failure"
DUPLICATE = "duplicate"
NEEDS_RECON = "needs_reconciliation"
IGNORE = "ignore"


class IllegalMove(ValueError):
    pass


def can_move(current, new):
    return new in ALLOWED.get(current, set())


def check_move(current, new):
    if not can_move(current, new):
        raise IllegalMove(f"payout attempt cannot move from {current} to {new}")


def can_start(attempt_statuses, txn_payout_status):
    """May a new payout be sent for this payment? Returns (ok, reason)."""
    if SUCCESS in attempt_statuses or txn_payout_status == "paid":
        return False, "This payout has already been paid"
    if UNKNOWN in attempt_statuses:
        return False, ("A previous payout attempt has an unknown result. Check the M-Pesa "
                       "statement and resolve it before sending again, or the supplier may be paid twice")
    if RECON in attempt_statuses:
        return False, "A previous payout attempt needs reconciliation before another can be sent"
    if PENDING in attempt_statuses or SUBMITTED in attempt_statuses:
        return False, "A payout is already in progress for this order"
    if not attempt_statuses and txn_payout_status in ("processing", "failed"):
        return False, "Earlier payout state is unclear. Check the M-Pesa statement and resolve it first"
    return True, None


def classify_submit_error(exc):
    """
    Did Safaricom definitely refuse the request (FAILED), or can we not tell (UNKNOWN)?
    A 4xx answer means it read the request and said no (except 408 and 429).
    Timeouts, dropped connections and 5xx answers are UNKNOWN: the money may have moved.
    """
    response = getattr(exc, "response", None)
    code = getattr(response, "status_code", None)
    if isinstance(code, int) and 400 <= code < 500 and code not in (408, 429):
        return FAILED
    return UNKNOWN


def parse_amount(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError):
        return None


def decide_result(status, result_code, receipt, paid_amount, expected_amount, receipt_used_elsewhere):
    """What a B2C result callback may do to an attempt. Returns (action, reason)."""
    if status == SUCCESS:
        return DUPLICATE, None

    if result_code == 0:
        if not receipt:
            return NEEDS_RECON, "Success result had no M-Pesa receipt"
        if receipt_used_elsewhere:
            return NEEDS_RECON, "This receipt is already recorded on another payout"
        paid = parse_amount(paid_amount)
        if paid is None or paid != Decimal(int(expected_amount)):
            return NEEDS_RECON, f"Paid amount {paid_amount} differs from the {expected_amount} we sent"
        if status == FAILED:
            return NEEDS_RECON, "A success result arrived after the attempt was recorded as failed"
        if status == RECON:
            return IGNORE, None           # a person is already looking at it
        return APPLY_SUCCESS, None

    # a failure result
    if status in (PENDING, SUBMITTED, UNKNOWN):
        return APPLY_FAILURE, None
    if status == FAILED:
        return DUPLICATE, None
    return IGNORE, None
