# app/services/payment_service.py
#
# WHY THIS FILE EXISTS:
# Connects orders to M-Pesa payments.
# Orchestrates the full payment lifecycle:
# - Create PaymentTransaction record
# - Initiate STK Push
# - Handle callback from Safaricom
# - Update order status on payment confirmation
# - Queue fisher payout
#
# Retail flow (STK Push):
# place_order → initiate_stk_push → webhook_callback → confirm_payment
#
# Institutional flow (credit):
# place_order → create_credit_transaction → admin_confirms → confirm_payment

from sqlalchemy.orm import Session
from fastapi import HTTPException
from datetime import datetime, timezone, timedelta
from typing import Optional
import logging
import random
import string

from app.models.payment import (
    PaymentTransaction, PaymentStatus, PaymentChannel,
    PaymentMethod, PaymentDirection, PaymentPurpose,
    CreditStatus, PayoutStatus
)
from app.models.order import Order, OrderStatus
from app.models.inventory_lot import InventoryLot
from app.services.inventory_service import release_stock
from app.services.settlement_rules import (
    split_sale, may_queue_payout, may_confirm_order
)
from app.services.ledger_service import sync_ledger_safely

logger = logging.getLogger(__name__)


# ── TRANSACTION REFERENCE GENERATOR ──────────────────────────────
def generate_transaction_reference(db: Session) -> str:
    """
    Generate unique transaction reference.
    Format: MC-PAY-YYYYMMDD-XXXXX
    Example: MC-PAY-20260517-00042
    """
    from app.services.number_service import allocate_number

    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    return allocate_number(
        key=f"PAY-{today}",
        template=f"MC-PAY-{today}-{{seq:05d}}",
        is_taken=lambda c: db.query(PaymentTransaction.id).filter(
            PaymentTransaction.transaction_reference == c
        ).first() is not None,
    )


# ── CREATE PAYMENT TRANSACTION ────────────────────────────────────
def create_payment_transaction(
    db:               Session,
    order:            Order,
    payment_method:   PaymentMethod,
    payment_channel:  PaymentChannel,
    payer_user_id:    Optional[int] = None,
    is_credit_sale:   bool = False,
    credit_due_date:  Optional[datetime] = None,
    notes:            Optional[str] = None,
    manage_reservation: bool = True,
    commit:           bool = True,
) -> PaymentTransaction:
    """
    Create a PaymentTransaction record for an order.
    Called before initiating STK Push or recording manual payment.

    manage_reservation=False leaves order.reserved_until alone: a checkout
    attempt owns the hold (and pay-on-delivery orders have none).
    commit=False leaves the transaction open for the caller.
    """
    ref = generate_transaction_reference(db)

    # Calculate fee breakdown from order
    # commission_rate stored as string like "2.5%"
    try:
        rate = float(order.commission_rate.replace("%", "")) / 100
    except Exception:
        rate = 0.025

    subtotal   = round(order.quantity_kg * order.price_per_kg, 2)
    commission = order.platform_fee_kes
    total      = order.total_kes

    # Who is owed depends on who owned the fish
    lot = db.query(InventoryLot).filter(InventoryLot.id == order.lot_id).first()
    supplier_amount, marinecatch_amount = split_sale(
        lot.ownership_type if lot else None,
        total, order.net_to_fisher_kes, commission,
    )

    # Credit terms
    credit_status = CreditStatus.NOT_APPLICABLE
    if is_credit_sale:
        credit_status = CreditStatus.PENDING_APPROVAL

    # Reservation expiry — 10 minutes for retail STK Push
    # Null for credit/institutional buyers
    reserved_until = None
    if manage_reservation and not is_credit_sale and payment_method == PaymentMethod.MPESA_STK:
        reserved_until = datetime.now(timezone.utc) + timedelta(minutes=10)

    txn = PaymentTransaction(
        transaction_reference = ref,
        order_id              = order.id,
        payer_user_id         = payer_user_id or order.buyer_id,
        payee_user_id         = order.fisherman_id,
        payment_direction     = PaymentDirection.INBOUND,
        payment_purpose       = PaymentPurpose.ORDER_PAYMENT,
        payment_channel       = payment_channel,
        payment_method        = payment_method,
        payment_provider      = "safaricom" if payment_channel == PaymentChannel.MPESA else None,
        currency              = "KES",
        exchange_rate         = 1.0,
        subtotal_amount       = subtotal,
        commission_amount     = commission,
        storage_fee_amount    = 0.0,
        handling_fee_amount   = 0.0,
        qa_fee_amount         = 0.0,
        logistics_fee_amount  = 0.0,
        tax_amount            = 0.0,
        total_amount          = total,
        payment_status        = PaymentStatus.PENDING,
        is_credit_sale        = is_credit_sale,
        credit_due_date       = credit_due_date,
        credit_status         = credit_status,
        supplier_amount       = supplier_amount,
        marinecatch_amount    = marinecatch_amount,
        payout_status         = (PayoutStatus.PENDING if supplier_amount
                                 else PayoutStatus.NOT_APPLICABLE),
        country               = "KE",
        notes                 = notes,
    )

    db.add(txn)

    # Update order reserved_until for retail buyers
    if reserved_until:
        order.reserved_until = reserved_until

    if not commit:
        db.flush()
        return txn
    db.commit()
    db.refresh(txn)
    return txn


# ── INITIATE STK PUSH ─────────────────────────────────────────────
async def initiate_stk_push(
    db:           Session,
    txn:          PaymentTransaction,
    phone_number: str,
) -> dict:
    """
    Send STK Push to buyer's phone and update transaction.
    Returns Safaricom response.
    """
    from app.services.mpesa_service import stk_push

    try:
        response = await stk_push(
            phone_number          = phone_number,
            amount                = txn.total_amount,
            transaction_reference = txn.transaction_reference,
            description           = f"MarineCatch {txn.transaction_reference}"
        )

        # Store Safaricom IDs for webhook matching
        txn.checkout_request_id  = response.get("CheckoutRequestID")
        txn.merchant_request_id  = response.get("MerchantRequestID")
        txn.mpesa_phone_number   = phone_number
        txn.payment_status       = PaymentStatus.PROCESSING

        db.commit()
        db.refresh(txn)

        return {
            "success":              True,
            "transaction_reference": txn.transaction_reference,
            "checkout_request_id":  txn.checkout_request_id,
            "message":              f"STK Push sent to {phone_number}. Enter your M-Pesa PIN to complete payment.",
            "amount":               txn.total_amount,
            "expires_in_minutes":   10,
        }

    except Exception as e:
        txn.payment_status = PaymentStatus.FAILED
        db.commit()
        raise HTTPException(
            status_code=502,
            detail=f"M-Pesa STK Push failed: {str(e)}"
        )


# ── HANDLE M-PESA CALLBACK ────────────────────────────────────────
def _v(x):
    return getattr(x, "value", x)


def _mask_phone(phone):
    phone = str(phone or "")
    return ("*" * max(len(phone) - 4, 0)) + phone[-4:] if phone else None


def handle_mpesa_callback(
    db:       Session,
    callback: dict,
) -> dict:
    """
    Process a callback from Safaricom after an STK Push.

    A successful callback is not the same as a reconciled order. Orders are
    confirmed only when the callback matches the checkout we are waiting on:
    right checkout ID, still awaiting payment, receipt not seen before, and
    the amount equal to what we asked for. Anything else is stored as
    'quarantined' in mpesa_callbacks for an admin and never confirms an order.
    Repeating a callback changes nothing (the receipt is unique).

    ResultCode 0 = success, 1 = insufficient funds,
    1032 = user cancelled, 1037 = timeout.
    """
    from sqlalchemy.exc import IntegrityError
    from app.models.checkout_attempt import CheckoutAttempt
    from app.models.mpesa_callback import MpesaCallback
    from app.services import checkout_service as cks
    from app.services import checkout_states as cs
    from app.services import callback_rules as rules

    stk = callback.get("Body", {}).get("stkCallback", {})
    result_code = stk.get("ResultCode")
    checkout_id = stk.get("CheckoutRequestID")
    items = stk.get("CallbackMetadata", {}).get("Item", []) or []
    meta = {i.get("Name"): i.get("Value") for i in items if isinstance(i, dict)}
    receipt = meta.get("MpesaReceiptNumber")
    paid_amount = meta.get("Amount")

    # Lock what this callback can change, so two copies of it run one after the other.
    attempt = None
    if checkout_id:
        attempt = (db.query(CheckoutAttempt)
                   .filter(CheckoutAttempt.checkout_request_id == checkout_id)
                   .with_for_update().first())
    if attempt:
        orders, txns = cks._load(db, attempt)
    else:
        txns = (db.query(PaymentTransaction)
                .filter(PaymentTransaction.checkout_request_id == checkout_id)
                .with_for_update().all()) if checkout_id else []
        orders = [db.query(Order).filter(Order.id == t.order_id).first() for t in txns]
        orders = [o for o in orders if o]

    receipt_seen = bool(receipt) and db.query(MpesaCallback.id).filter(
        MpesaCallback.receipt == receipt).first() is not None

    if attempt:
        expected = attempt.stk_amount_kes
        attempt_status = attempt.status
    elif txns:
        expected = int(round(sum(t.total_amount for t in txns)))
        attempt_status = None
    else:
        expected = 0
        attempt_status = "none"

    decision, reason = rules.decide(
        result_code, receipt, paid_amount, expected, receipt_seen,
        attempt_status,
        [_v(t.payment_status) for t in txns],
        [_v(o.status) for o in orders],
    )

    if decision == rules.DUPLICATE:
        return {"status": "duplicate", "receipt": receipt}

    def record(outcome, why=None):
        paid = rules.parse_amount(paid_amount)
        db.add(MpesaCallback(
            checkout_request_id=checkout_id,
            merchant_request_id=stk.get("MerchantRequestID"),
            receipt=receipt if result_code == 0 else None,
            amount_kes=paid, result_code=result_code,
            result_desc=stk.get("ResultDesc"),
            phone_masked=_mask_phone(meta.get("PhoneNumber")),
            outcome=outcome, reason=why,
            attempt_id=attempt.id if attempt else None,
        ))
        db.flush()

    # ── Not safe to apply: keep the evidence, change no order ────
    if decision == rules.QUARANTINE:
        try:
            record("quarantined", reason)
            if attempt and cs.can_move(attempt.status, cs.RECON):
                cks.move(attempt, cs.RECON)
                attempt.failure_reason = reason
            db.commit()
        except IntegrityError:
            db.rollback()
            return {"status": "duplicate", "receipt": receipt}
        logger.warning("M-Pesa callback quarantined (checkout %s): %s", checkout_id, reason)
        return {"status": "quarantined", "reason": reason}

    # ── Safaricom says the payment did not happen ────────────────
    if decision == rules.FAILED_RESULT:
        record("failed", stk.get("ResultDesc"))
        if attempt:
            if attempt.status in cs.OPEN:
                final = cs.EXPIRED if result_code in (1037, 1032) else cs.FAILED
                cks.release_attempt(db, attempt, final, stk.get("ResultDesc"))
            else:
                db.commit()
        else:
            for txn in txns:
                if _v(txn.payment_status) == "paid":
                    continue
                txn.payment_status = (PaymentStatus.EXPIRED if result_code in (1037, 1032)
                                      else PaymentStatus.FAILED)
            db.commit()
        return {
            "status":      "failed",
            "result_code": result_code,
            "message":     stk.get("ResultDesc"),
        }

    # ── Money matches: confirm every order in the checkout ───────
    try:
        record("applied")
    except IntegrityError:
        db.rollback()
        return {"status": "duplicate", "receipt": receipt}

    now = datetime.now(timezone.utc)
    orders_by_id = {o.id: o for o in orders}
    for txn in txns:
        txn.mpesa_receipt_number = receipt
        txn.payment_status       = PaymentStatus.PAID
        txn.paid_at              = now
        order = orders_by_id.get(txn.order_id)
        if order:
            if may_queue_payout(txn.supplier_amount, txn.payout_status, order.status):
                txn.payout_status = PayoutStatus.PENDING
            if may_confirm_order(order.status):
                order.status = OrderStatus.CONFIRMED
            order.reserved_until = None
    if attempt:
        if attempt.status == cs.STK_INITIATED:
            cks.move(attempt, cs.AWAITING_PAYMENT)
        cks.move(attempt, cs.PAID)
    db.commit()

    for txn in txns:
        sync_ledger_safely(db, txn.order_id)
    return {
        "status":  "success",
        "receipt": receipt,
        "amount":  sum(t.total_amount for t in txns),
    }


def handle_mpesa_b2c_callback(
    db:       Session,
    callback: dict,
) -> dict:
    """
    Process callback from Safaricom after a B2C fisher payout.
    Safaricom sends this to MPESA_CALLBACK_URL + "/b2c/result".

    ResultCode 0 = success — payout reached the fisher
    Any other code = failure (insufficient float, invalid number, etc.)
    """
    result = callback.get("Result", {})
    result_code      = result.get("ResultCode")
    conversation_id  = result.get("ConversationID")

    if not conversation_id:
        return {"status": "ignored", "reason": "no conversation ID"}

    txn = db.query(PaymentTransaction).filter(
        PaymentTransaction.payout_reference == conversation_id
    ).first()

    if not txn:
        return {"status": "ignored", "reason": "transaction not found"}

    if result_code == 0:
        params = result.get("ResultParameters", {}).get("ResultParameter", [])
        meta = {p["Key"]: p.get("Value") for p in params}

        txn.payout_status = PayoutStatus.PAID
        txn.payout_date    = datetime.now(timezone.utc)
        receipt = meta.get("TransactionReceipt")
        if receipt:
            txn.payout_reference = receipt

        db.commit()
        sync_ledger_safely(db, txn.order_id)
        return {"status": "success", "receipt": receipt}
    else:
        txn.payout_status = PayoutStatus.FAILED
        db.commit()
        return {
            "status":      "failed",
            "result_code": result_code,
            "message":     result.get("ResultDesc"),
        }
    
# ── EXPIRE STALE RESERVATIONS ─────────────────────────────────────
def expire_stale_reservations(db: Session) -> int:
    """
    Release stock for orders past their reservation window.
    Call this periodically — every 2 minutes via background task.
    For MVP: call manually or on each new order placement.

    Returns count of orders expired.
    """
    now     = datetime.now(timezone.utc)
    # Orders that belong to a checkout attempt are released by
    # checkout_service.expire_open_attempts; this handles the older ones.
    expired = db.query(Order).filter(
        Order.status         == OrderStatus.PENDING_PAYMENT,
        Order.reserved_until != None,
        Order.reserved_until <= now,
        Order.checkout_attempt_id == None,
    ).with_for_update(skip_locked=True).all()

    count = 0
    for order in expired:
        # Release inventory (once)
        if order.stock_settled_at is None:
            if order.lot_id and order.quantity_kg:
                release_stock(db, order.lot_id, order.quantity_kg)
            order.stock_settled_at = now

        # Cancel order
        order.status = OrderStatus.CANCELLED

        # Mark payment as expired
        txn = db.query(PaymentTransaction).filter(
            PaymentTransaction.order_id == order.id,
            PaymentTransaction.payment_status == PaymentStatus.PROCESSING,
        ).first()
        if txn:
            txn.payment_status = PaymentStatus.EXPIRED

        count += 1

    if count > 0:
        db.commit()

    return count


# ── GET PAYMENT BY ORDER ──────────────────────────────────────────
def get_payment_by_order(db: Session, order_id: int) -> Optional[PaymentTransaction]:
    """Get the most recent payment transaction for an order."""
    return db.query(PaymentTransaction).filter(
        PaymentTransaction.order_id == order_id
    ).order_by(PaymentTransaction.created_at.desc()).first()


# ── GET PAYMENT BY REFERENCE ──────────────────────────────────────
def confirm_payment_manually(
    db:               Session,
    order_id:         int,
    confirmed_by:     str,
    payment_method:   str = "cash",
    payment_reference: Optional[str] = None,
    notes:            Optional[str] = None,
) -> PaymentTransaction:
    """
    Admin manually confirms a payment through any channel.
    Creates the PaymentTransaction if one doesn't already exist —
    covers orders placed without going through the STK Push flow
    (phone orders, WhatsApp, LPO, or any order where payment
    happened outside the app).
    """
    order = db.query(Order).filter(Order.id == order_id).with_for_update().first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if order.status in [OrderStatus.CANCELLED]:
        raise HTTPException(
            status_code=400,
            detail="Cannot confirm payment for a cancelled order"
        )

    # An order inside a live M-Pesa checkout is waiting for the buyer's PIN.
    # Confirming it by hand now could be followed by a second, real payment.
    if order.checkout_attempt_id:
        from app.models.checkout_attempt import CheckoutAttempt
        att = db.query(CheckoutAttempt).filter(
            CheckoutAttempt.id == order.checkout_attempt_id).first()
        if att and att.status in ("stk_initiated", "awaiting_payment"):
            raise HTTPException(
                status_code=400,
                detail=("This order is part of an M-Pesa checkout that is still waiting "
                        "for the buyer. Wait for it to be paid or to expire, then try again.")
            )

    txn = get_payment_by_order(db, order_id)

    # Confirming twice must not rewrite a payment that is already recorded
    if txn and txn.payment_status == PaymentStatus.PAID:
        return txn

    method_map = {
        "cash":          (PaymentMethod.CASH, PaymentChannel.CASH),
        "mpesa_manual":  (PaymentMethod.MPESA_PAYBILL, PaymentChannel.MPESA),
        "bank_transfer": (PaymentMethod.BANK_TRANSFER, PaymentChannel.BANK),
        "card":          (PaymentMethod.CARD_ONLINE, PaymentChannel.CARD),
        "credit_terms":  (PaymentMethod.CREDIT_TERMS, PaymentChannel.CREDIT),
    }
    pm, pc = method_map.get(payment_method, (PaymentMethod.CASH, PaymentChannel.CASH))

    if not txn:
        txn = create_payment_transaction(
            db=db,
            order=order,
            payment_method=pm,
            payment_channel=pc,
            payer_user_id=order.buyer_id,
        )

    txn.payment_status = (
        PaymentStatus.ON_CREDIT if payment_method == "credit_terms" else PaymentStatus.PAID
    )
    txn.confirmed_by      = confirmed_by
    txn.paid_at           = datetime.now(timezone.utc)
    if may_queue_payout(txn.supplier_amount, txn.payout_status, order.status):
        txn.payout_status = PayoutStatus.PENDING
    txn.payment_method    = pm
    txn.payment_channel   = pc
    if payment_reference:
        txn.bank_reference = payment_reference
    txn.notes = notes

    if payment_method != "credit_terms" and may_confirm_order(order.status):
        order.status = OrderStatus.CONFIRMED
    order.reserved_until = None

    db.commit()
    sync_ledger_safely(db, order_id)
    db.refresh(txn)
    return txn

# ── FISHER PAYOUT ─────────────────────────────────────────────────
async def initiate_fisher_payout(
    db:       Session,
    order_id: int,
    admin:    str,
) -> dict:
    """
    Trigger B2C payout to fisher after order is delivered.
    Called when order status moves to DELIVERED.

    Flow:
    1. Get the order and find the fisher
    2. Get the payment transaction
    3. Calculate fisher's payout amount
    4. Send B2C payment to fisher's phone
    5. Update payout status
    """
    from app.services.mpesa_service import b2c_payment

    # Get order
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    # Order must be delivered
    if order.status != OrderStatus.DELIVERED:
        raise HTTPException(
            status_code=400,
            detail=f"Order must be DELIVERED before payout. Current: {order.status.value}"
        )

    # Get payment transaction
    txn = get_payment_by_order(db, order_id)
    if not txn:
        raise HTTPException(
            status_code=404,
            detail="No payment transaction found for this order"
        )

    # Payment must be confirmed
    if txn.payment_status != PaymentStatus.PAID:
        raise HTTPException(
            status_code=400,
            detail=f"Payment must be PAID before fisher payout. Current: {txn.payment_status.value}"
        )

        # Get fisher's phone number
    from app.models.user import User
    fisher = db.query(User).filter(User.id == order.fisherman_id).first()
    if not fisher:
        raise HTTPException(
            status_code=404,
            detail="Fisher not found for this order"
        )

    if not fisher.phone:
        raise HTTPException(
            status_code=400,
            detail="Fisher has no phone number registered for M-Pesa payout"
        )

    payout_amount = txn.supplier_amount
    if not payout_amount or payout_amount <= 0:
        raise HTTPException(
            status_code=400,
            detail="Invalid payout amount"
        )

    # Generate payout reference
    payout_ref = f"MC-PAYOUT-{order_id}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"

        # Atomically claim the payout — only succeeds if no concurrent
    # request has already claimed it. Prevents double-payout if two
    # admins trigger this simultaneously, or a request is retried.
    claimed = db.query(PaymentTransaction).filter(
        PaymentTransaction.id == txn.id,
        PaymentTransaction.payout_status.in_([
            PayoutStatus.PENDING, PayoutStatus.NOT_APPLICABLE, PayoutStatus.FAILED
        ])
    ).update({"payout_status": PayoutStatus.PROCESSING}, synchronize_session=False)
    db.commit()

    if claimed == 0:
        raise HTTPException(
            status_code=409,
            detail="Payout already in progress or completed for this order"
        )

    db.refresh(txn)

    try:
        # Send B2C payment
        response = await b2c_payment(
            phone_number          = fisher.phone,
            amount                = payout_amount,
            transaction_reference = payout_ref,
            remarks               = f"MarineCatch payout order {order_id}"
        )

        # Update transaction with payout details
        txn.payout_status    = PayoutStatus.PROCESSING
        txn.payout_reference = response.get("ConversationID", payout_ref)
        txn.confirmed_by     = admin
        db.commit()

        return {
            "success":        True,
            "order_id":       order_id,
            "fisher_name":    fisher.name,
            "fisher_phone":   fisher.phone,
            "payout_amount":  payout_amount,
            "payout_ref":     payout_ref,
            "message":        f"Payout of KES {payout_amount} initiated to {fisher.name} ({fisher.phone})"
        }

    except Exception as e:
        txn.payout_status = PayoutStatus.FAILED
        db.commit()
        raise HTTPException(
            status_code=502,
            detail=f"B2C payout failed: {str(e)}"
        )


def confirm_fisher_payout_manually(
    db:               Session,
    order_id:         int,
    confirmed_by:     str,
    payout_method:    str = "cash",
    # cash, mpesa_manual, bank_transfer
    payout_reference: Optional[str] = None,
    notes:            Optional[str] = None,
) -> PaymentTransaction:
    """
    Admin manually confirms a fisher payout that happened outside
    the automated B2C flow — cash paid in person, a manual M-Pesa
    send, or bank transfer. Covers the same real-world gap as
    confirm_payment_manually(), but for the supplier/fisher side
    of the transaction.
    """
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    txn = get_payment_by_order(db, order_id)
    if not txn:
        raise HTTPException(
            status_code=404,
            detail="No payment transaction found for this order — buyer payment must be recorded first"
        )
    if not txn.supplier_amount:
        raise HTTPException(status_code=400, detail="No supplier payout is due on this sale")
    if txn.payout_status == PayoutStatus.PAID:
        raise HTTPException(status_code=400, detail="This payout is already marked as paid")

    txn.payout_status    = PayoutStatus.PAID
    txn.payout_date       = datetime.now(timezone.utc)
    txn.payout_reference  = payout_reference or f"MANUAL-{payout_method.upper()}"
    txn.confirmed_by      = confirmed_by
    if notes:
        existing_notes = txn.notes or ""
        txn.notes = f"{existing_notes}\n[Payout] {notes}".strip()

    db.commit()
    sync_ledger_safely(db, order_id)
    db.refresh(txn)
    return txn    