"""
Supplier payouts that can be recovered. Every try is a PayoutAttempt row.

  begin_attempt     -> PENDING   (before any money is sent; blocks a second payout)
  mark_submitted    -> SUBMITTED (Safaricom accepted the request)
  record_submit_error -> FAILED if Safaricom clearly refused, else UNKNOWN
  apply_result      -> SUCCESS / FAILED / RECONCILIATION_REQUIRED from the callback
  apply_timeout     -> UNKNOWN
  resolve           -> an admin settles UNKNOWN / RECONCILIATION_REQUIRED after
                       checking the M-Pesa statement

The payment record's payout_status stays PROCESSING for every state that is
not settled, so nothing downstream treats an uncertain payout as paid or failed.
"""
import logging
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.models.payment import PaymentTransaction, PayoutStatus
from app.models.payout_attempt import PayoutAttempt
from app.services import payout_rules as rules
from app.services.ledger_service import sync_ledger_safely

logger = logging.getLogger(__name__)


def _v(x):
    return getattr(x, "value", x)


def move(attempt, new_state):
    rules.check_move(attempt.status, new_state)
    attempt.status = new_state


def begin_attempt(db, txn_id, order_id, amount_kes, admin):
    """Reserve the right to pay: lock the payment, check no payout is open or paid, add a PENDING row."""
    txn = (db.query(PaymentTransaction).filter(PaymentTransaction.id == txn_id)
           .with_for_update().first())
    existing = [a.status for a in db.query(PayoutAttempt)
                .filter(PayoutAttempt.payment_transaction_id == txn_id).all()]
    ok, reason = rules.can_start(existing, _v(txn.payout_status))
    if not ok:
        db.rollback()
        raise HTTPException(status_code=409, detail=reason)
    attempt = PayoutAttempt(
        internal_reference=f"MC-PO-{order_id}-{len(existing) + 1}",
        payment_transaction_id=txn_id, order_id=order_id,
        amount_kes=int(round(amount_kes)), status=rules.PENDING, created_by=admin)
    txn.payout_status = PayoutStatus.PROCESSING
    txn.confirmed_by = admin
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return attempt


def _txn(db, attempt):
    return (db.query(PaymentTransaction)
            .filter(PaymentTransaction.id == attempt.payment_transaction_id)
            .with_for_update().first())


def mark_submitted(db, attempt, response):
    move(attempt, rules.SUBMITTED)
    attempt.conversation_id = response.get("ConversationID")
    attempt.originator_conversation_id = response.get("OriginatorConversationID")
    db.commit()


def record_submit_error(db, attempt, error):
    """Returns 'failed' or 'unknown'."""
    db.rollback()
    outcome = rules.classify_submit_error(error)
    move(attempt, outcome)
    attempt.failure_reason = f"{type(error).__name__}: {error}"[:500]
    if outcome == rules.FAILED:
        txn = _txn(db, attempt)
        txn.payout_status = PayoutStatus.FAILED
    db.commit()
    return outcome


def mark_rejected(db, attempt, response):
    """Safaricom answered, but not with an acceptance."""
    move(attempt, rules.FAILED)
    attempt.failure_reason = f"Safaricom did not accept the request: {response}"[:500]
    _txn(db, attempt).payout_status = PayoutStatus.FAILED
    db.commit()


def _settle_success(db, attempt, receipt, now):
    move(attempt, rules.SUCCESS)
    attempt.provider_receipt = receipt
    txn = _txn(db, attempt)
    txn.payout_status = PayoutStatus.PAID
    txn.payout_date = now
    txn.payout_reference = receipt
    return txn


def apply_result(db, callback):
    """Process a B2C result from Safaricom. Safe to receive any number of times."""
    result = callback.get("Result", {})
    conversation_id = result.get("ConversationID")
    originator = result.get("OriginatorConversationID")
    code = result.get("ResultCode")
    try:
        code = int(code)
    except (TypeError, ValueError):
        pass

    q = db.query(PayoutAttempt)
    attempt = None
    if conversation_id:
        attempt = q.filter(PayoutAttempt.conversation_id == conversation_id).with_for_update().first()
    if not attempt and originator:
        attempt = (db.query(PayoutAttempt)
                   .filter(PayoutAttempt.originator_conversation_id == originator)
                   .with_for_update().first())
    if not attempt:
        logger.warning("B2C result for unknown conversation %s", conversation_id)
        return {"status": "ignored", "reason": "no payout attempt matches this conversation"}

    params = result.get("ResultParameters", {}).get("ResultParameter", []) or []
    meta = {p.get("Key"): p.get("Value") for p in params if isinstance(p, dict)}
    receipt = meta.get("TransactionReceipt")
    used_elsewhere = bool(receipt) and db.query(PayoutAttempt.id).filter(
        PayoutAttempt.provider_receipt == receipt, PayoutAttempt.id != attempt.id).first() is not None

    action, reason = rules.decide_result(
        attempt.status, code, receipt, meta.get("TransactionAmount"),
        attempt.amount_kes, used_elsewhere)

    attempt.result_code = code if isinstance(code, int) else None
    attempt.result_desc = result.get("ResultDesc")

    if action in (rules.DUPLICATE, rules.IGNORE):
        db.commit()
        return {"status": "duplicate" if action == rules.DUPLICATE else "ignored"}

    if action == rules.NEEDS_RECON:
        move(attempt, rules.RECON)
        attempt.failure_reason = reason
        db.commit()
        logger.warning("Payout %s needs reconciliation: %s", attempt.internal_reference, reason)
        return {"status": "reconciliation_required", "reason": reason}

    if action == rules.APPLY_FAILURE:
        move(attempt, rules.FAILED)
        attempt.failure_reason = result.get("ResultDesc")
        _txn(db, attempt).payout_status = PayoutStatus.FAILED
        db.commit()
        return {"status": "failed", "result_code": code, "message": result.get("ResultDesc")}

    try:
        txn = _settle_success(db, attempt, receipt, datetime.now(timezone.utc))
        order_id = txn.order_id
        db.commit()
    except IntegrityError:
        db.rollback()
        return {"status": "duplicate"}
    sync_ledger_safely(db, order_id)
    return {"status": "success", "receipt": receipt}


def apply_timeout(db, callback):
    """Safaricom says the request timed out. We still cannot tell whether money moved."""
    result = callback.get("Result", {})
    conversation_id = result.get("ConversationID")
    if not conversation_id:
        return {"status": "ignored"}
    attempt = (db.query(PayoutAttempt).filter(PayoutAttempt.conversation_id == conversation_id)
               .with_for_update().first())
    if attempt and attempt.status in (rules.PENDING, rules.SUBMITTED):
        move(attempt, rules.UNKNOWN)
        attempt.failure_reason = "Safaricom reported a timeout. Check the M-Pesa statement."
        db.commit()
        return {"status": "unknown"}
    db.rollback()
    return {"status": "ignored"}


def resolve(db, attempt_id, outcome, admin, note, receipt=None):
    """
    An admin settles an UNKNOWN or RECONCILIATION_REQUIRED attempt after checking
    the M-Pesa statement. outcome 'success' needs the receipt; 'failed' allows a new payout.
    """
    attempt = (db.query(PayoutAttempt).filter(PayoutAttempt.id == attempt_id)
               .with_for_update().first())
    if not attempt:
        raise HTTPException(status_code=404, detail="Payout attempt not found")
    if attempt.status not in (rules.UNKNOWN, rules.RECON):
        raise HTTPException(status_code=400,
                            detail=f"Only unknown or reconciliation_required attempts can be resolved (this one is {attempt.status})")
    if outcome not in ("success", "failed"):
        raise HTTPException(status_code=400, detail="outcome must be success or failed")
    if not note or len(note.strip()) < 3:
        raise HTTPException(status_code=400, detail="A note saying what you checked is required")

    now = datetime.now(timezone.utc)
    order_id = attempt.order_id
    try:
        if outcome == "success":
            if not receipt or len(receipt.strip()) < 6:
                raise HTTPException(status_code=400, detail="The M-Pesa receipt number is required")
            _settle_success(db, attempt, receipt.strip().upper(), now)
        else:
            move(attempt, rules.FAILED)
            _txn(db, attempt).payout_status = PayoutStatus.FAILED
        attempt.resolved_by, attempt.resolved_at, attempt.resolution_note = admin, now, note
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="That receipt is already recorded on another payout")
    if outcome == "success":
        sync_ledger_safely(db, order_id)
    return attempt


def open_attempts_for(db, txn_id):
    return [a for a in db.query(PayoutAttempt)
            .filter(PayoutAttempt.payment_transaction_id == txn_id).all()
            if a.status in rules.IN_FLIGHT]


def mark_stale_unknown(db, minutes=30):
    """
    An attempt that has had no result for a while (the server stopped mid-request,
    or the callback never arrived) becomes UNKNOWN so it shows up for an admin
    and blocks a second payout. Returns how many were changed.
    """
    from datetime import timedelta
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    rows = (db.query(PayoutAttempt)
            .filter(PayoutAttempt.status.in_((rules.PENDING, rules.SUBMITTED)),
                    PayoutAttempt.created_at <= cutoff)
            .with_for_update(skip_locked=True).limit(50).all())
    for a in rows:
        move(a, rules.UNKNOWN)
        a.failure_reason = f"No result from Safaricom after {minutes} minutes. Check the M-Pesa statement."
    if rows:
        db.commit()
    return len(rows)
