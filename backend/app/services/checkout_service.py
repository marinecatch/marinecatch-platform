"""
Checkout attempts: make a cart checkout all-or-nothing and recoverable.

Flow (cart, pay now):
  validate everything (cart, prices, phone)  -> nothing is saved if this fails
  create the attempt + all orders + stock reservations in ONE transaction
  create the payment records, then call Safaricom
  success -> awaiting_payment ; failure -> release everything at once
  abandoned -> the expiry job releases the stock when expires_at passes

Safaricom cannot join a database transaction, so the attempt row records how
far we got. An attempt stuck in the middle of the Safaricom call is marked
reconciliation_required instead of being silently treated as failed.
"""
import logging
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.services import checkout_states as cs

logger = logging.getLogger(__name__)

CART_HOLD_MINUTES = 15


def _consts():
    from app.models.order import OrderStatus
    from app.models.payment import PaymentStatus
    return SimpleNamespace(
        order_pending=OrderStatus.PENDING_PAYMENT,
        order_cancelled=OrderStatus.CANCELLED,
        txn_unpaid=(PaymentStatus.PENDING, PaymentStatus.PROCESSING),
        txn_paid=PaymentStatus.PAID,
        txn_failed=PaymentStatus.FAILED,
        txn_expired=PaymentStatus.EXPIRED,
    )


def move(attempt, new_state):
    cs.check_move(attempt.status, new_state)
    attempt.status = new_state


def release_core(attempt, orders, txns, release_stock, final_state, reason, k):
    """
    Cancel the attempt's unpaid orders, give their stock back exactly once and
    close the unpaid payment records. If any payment is already PAID the stock
    is left alone and the attempt goes to reconciliation_required instead.
    Pure apart from the objects passed in, so it can be tested without a database.
    Returns the list of order ids released.
    """
    if any(t.payment_status == k.txn_paid for t in txns):
        move(attempt, cs.RECON)
        attempt.failure_reason = "A payment arrived while the checkout was being closed"
        return []
    released = []
    for o in orders:
        if o.status != k.order_pending:
            continue                      # already cancelled, paid or delivered
        if getattr(o, "stock_settled_at", None) is not None:
            continue                      # its hold already ended
        release_stock(o.lot_id, o.quantity_kg)
        o.status = k.order_cancelled
        o.updated_by = "system"
        o.reserved_until = None
        o.stock_settled_at = datetime.now(timezone.utc)
        released.append(o.id)
    unpaid_state = k.txn_failed if final_state == cs.FAILED else k.txn_expired
    for t in txns:
        if t.payment_status in k.txn_unpaid:
            t.payment_status = unpaid_state
    move(attempt, final_state)
    if reason:
        attempt.failure_reason = reason
    return released


def _load(db, attempt):
    from app.models.order import Order
    from app.models.payment import PaymentTransaction
    orders = (db.query(Order).filter(Order.checkout_attempt_id == attempt.id)
              .order_by(Order.id).with_for_update().all())
    txns = []
    if orders:
        txns = (db.query(PaymentTransaction)
                .filter(PaymentTransaction.order_id.in_([o.id for o in orders])).all())
    return orders, txns


def release_attempt(db, attempt, final_state, reason=None):
    """Release one attempt in a single transaction. Commits."""
    from app.services.inventory_service import release_stock
    orders, txns = _load(db, attempt)
    released = release_core(
        attempt, orders, txns,
        lambda lot_id, kg: release_stock(db, lot_id, kg),
        final_state, reason, _consts())
    db.commit()
    return released


def expire_open_attempts(db, now=None, batch=50):
    """
    Release every attempt whose hold has run out. Safe to run from several
    workers at once: rows another worker is handling are skipped.
    Returns (expired, needs_reconciliation).
    """
    from app.models.checkout_attempt import CheckoutAttempt
    now = now or datetime.now(timezone.utc)
    due = (db.query(CheckoutAttempt)
           .filter(CheckoutAttempt.status.in_(cs.OPEN),
                   CheckoutAttempt.expires_at != None,       # noqa: E711
                   CheckoutAttempt.expires_at <= now)
           .order_by(CheckoutAttempt.id)
           .with_for_update(skip_locked=True).limit(batch).all())
    expired = recon = 0
    for a in due:
        try:
            if a.status == cs.STK_INITIATED:
                # we never learned whether Safaricom accepted the request
                release_attempt(db, a, cs.FAILED,
                                "Checkout expired while the M-Pesa request was in flight")
                a.status = cs.RECON
                db.commit()
                recon += 1
            else:
                release_attempt(db, a, cs.EXPIRED, "Not paid in time")
                expired += 1
        except Exception:
            db.rollback()
            logger.exception("could not expire checkout attempt %s", a.id)
    return expired, recon


def find_existing(db, buyer_id, key, fingerprint, window_minutes=3):
    """The attempt this request repeats, if any (same key, or same cart just now)."""
    from app.models.checkout_attempt import CheckoutAttempt
    if key:
        a = (db.query(CheckoutAttempt)
             .filter(CheckoutAttempt.buyer_id == buyer_id,
                     CheckoutAttempt.idempotency_key == key).first())
        if a:
            return a
    since = datetime.now(timezone.utc) - timedelta(minutes=window_minutes)
    return (db.query(CheckoutAttempt)
            .filter(CheckoutAttempt.buyer_id == buyer_id,
                    CheckoutAttempt.cart_fingerprint == fingerprint,
                    CheckoutAttempt.status.in_(cs.OPEN + (cs.PAID,)),
                    CheckoutAttempt.created_at >= since)
            .order_by(CheckoutAttempt.id.desc()).first())
