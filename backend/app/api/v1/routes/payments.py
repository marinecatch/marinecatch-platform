# app/api/v1/routes/payments.py
#
# WHY THIS FILE EXISTS:
# HTTP layer for all payment operations.
# Thin layer — validates input, calls payment_service, returns response.
#
# Endpoints:
#   POST /payments/initiate          → buyer initiates STK Push
#   POST /payments/mpesa/callback    → Safaricom webhook (no auth)
#   POST /payments/confirm           → admin manually confirms payment
#   GET  /payments/order/{order_id}  → get payment status for an order
#   POST /payments/expire            → admin manually triggers expiry check

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Request, HTTPException, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from app.database.connection import get_db
from app.api.v1.routes.users import get_current_user
from app.services.payment_service import (
    create_payment_transaction,
    initiate_stk_push,
    handle_mpesa_callback,
    handle_mpesa_b2c_callback,
    expire_stale_reservations,
    get_payment_by_order,
    confirm_payment_manually,
    initiate_fisher_payout,
)
from app.services.kcb_service import parse_kcb_callback
from app.models.payment import PaymentMethod, PaymentChannel, PaymentStatus, PayoutStatus, PaymentTransaction
from app.models.order import Order

router = APIRouter(prefix="/payments", tags=["Payments"])


# ── SCHEMAS ───────────────────────────────────────────────────────

class STKPushRequest(BaseModel):
    order_id:     int
    phone_number: str


class ManualConfirmRequest(BaseModel):
    order_id:       int
    confirmed_by:   Optional[str] = None
    payment_method: Optional[str] = "cash"
    notes:          Optional[str] = None


# ── INITIATE STK PUSH ─────────────────────────────────────────────

@router.post("/initiate")
async def initiate_payment(
    payload:     STKPushRequest,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """
    Buyer initiates M-Pesa STK Push payment for their order.
    Sends payment prompt to their phone.
    They have 10 minutes to complete payment before stock is released.

    Example:
    Neptune Hotels places order, gets STK Push to 0711000001.
    Enters PIN, payment confirmed, order moves to CONFIRMED.
    """
    # Get the order
    order = db.query(Order).filter(Order.id == payload.order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    # Security: buyer can only pay for their own order
    if order.buyer_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only pay for your own orders"
        )

    # Check order is in payable state
    if order.status.value not in ["pending_payment"]:
        raise HTTPException(
            status_code=400,
            detail=f"Order cannot be paid in current status: {order.status.value}"
        )

    # Create payment transaction record
    txn = create_payment_transaction(
        db=              db,
        order=           order,
        payment_method=  PaymentMethod.MPESA_STK,
        payment_channel= PaymentChannel.MPESA,
        payer_user_id=   current_user.id,
        is_credit_sale=  False,
        notes=           f"STK Push initiated by {current_user.name}",
    )

    # Send STK Push
    result = await initiate_stk_push(
        db=           db,
        txn=          txn,
        phone_number= payload.phone_number,
    )

    return result


# ── M-PESA CALLBACK (no auth — Safaricom calls this) ─────────────

@router.post("/mpesa/callback")
async def mpesa_callback(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Webhook endpoint for Safaricom M-Pesa callbacks.
    Safaricom calls this after STK Push is completed or fails.
    NO authentication — Safaricom doesn't send tokens.

    This endpoint must be publicly accessible.
    In production: set MPESA_CALLBACK_URL to your domain.
    In sandbox: use ngrok to expose localhost.
    """
    try:
        callback_data = await request.json()
    except Exception:
        return {"ResultCode": 0, "ResultDesc": "Accepted"}

    result = handle_mpesa_callback(db, callback_data)

    # Always return success to Safaricom
    return {"ResultCode": 0, "ResultDesc": "Accepted"}


# ── QUARANTINED CALLBACKS (admin) ────────────────────────────────

@router.get("/admin/callbacks")
def admin_list_callbacks(
    outcome: str = "quarantined",
    include_resolved: bool = False,
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """M-Pesa callbacks that did not match what we expected, newest first."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admin can view callbacks")
    from app.models.mpesa_callback import MpesaCallback
    q = db.query(MpesaCallback).filter(MpesaCallback.outcome == outcome)
    if not include_resolved:
        q = q.filter(MpesaCallback.resolved_at == None)   # noqa: E711
    rows = q.order_by(MpesaCallback.id.desc()).limit(200).all()
    return [{
        "id": r.id, "created_at": r.created_at, "receipt": r.receipt,
        "amount_kes": float(r.amount_kes) if r.amount_kes is not None else None,
        "checkout_request_id": r.checkout_request_id, "attempt_id": r.attempt_id,
        "phone": r.phone_masked, "reason": r.reason,
        "resolved_at": r.resolved_at, "resolved_by": r.resolved_by,
        "resolution_note": r.resolution_note,
    } for r in rows]


@router.post("/admin/callbacks/{callback_id}/resolve")
def admin_resolve_callback(
    callback_id: int,
    note: str = Query(..., min_length=3),
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Mark a quarantined callback as dealt with (refund sent, order fixed by hand, ...)."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admin can resolve callbacks")
    from app.models.mpesa_callback import MpesaCallback
    row = db.query(MpesaCallback).filter(MpesaCallback.id == callback_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Callback not found")
    if row.resolved_at:
        raise HTTPException(status_code=400, detail="Already resolved")
    row.resolved_at = datetime.now(timezone.utc)
    row.resolved_by = current_user.name
    row.resolution_note = note
    db.commit()
    return {"success": True}


# ── LEDGER AND STOCK CHECK (admin) ───────────────────────────────

@router.get("/admin/ledger-check")
def admin_ledger_check(
    repair: bool = False,
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Compare buyer receivables, supplier payables and each lot's reserved stock
    with the orders and payments behind them. repair=true fixes what can be
    fixed safely (missing ledger entries, reserved stock that was never released).
    Nothing is changed without repair=true.
    """
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admin can run the ledger check")
    from app.services.ledger_service import check_ledger, check_lot_stock
    return {"ledger": check_ledger(db, repair=repair),
            "stock": check_lot_stock(db, repair=repair)}


# ── SUPPLIER PAYOUT ATTEMPTS (admin) ─────────────────────────────

@router.get("/admin/payouts")
def admin_list_payout_attempts(
    status: str = "unknown,reconciliation_required",
    order_id: Optional[int] = None,
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Payout attempts, newest first. By default only the ones that need a person."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admin can view payout attempts")
    from app.models.payout_attempt import PayoutAttempt
    q = db.query(PayoutAttempt)
    if order_id:
        q = q.filter(PayoutAttempt.order_id == order_id)
    else:
        q = q.filter(PayoutAttempt.status.in_([s.strip() for s in status.split(",") if s.strip()]))
    rows = q.order_by(PayoutAttempt.id.desc()).limit(200).all()
    return [{
        "id": r.id, "reference": r.internal_reference, "order_id": r.order_id,
        "amount_kes": r.amount_kes, "status": r.status,
        "conversation_id": r.conversation_id, "receipt": r.provider_receipt,
        "result_code": r.result_code, "result_desc": r.result_desc,
        "reason": r.failure_reason, "created_by": r.created_by, "created_at": r.created_at,
        "resolved_by": r.resolved_by, "resolved_at": r.resolved_at,
        "resolution_note": r.resolution_note,
    } for r in rows]


class PayoutResolve(BaseModel):
    outcome: str                       # success | failed
    note: str
    receipt: Optional[str] = None      # required when outcome is success


@router.post("/admin/payouts/{attempt_id}/resolve")
def admin_resolve_payout_attempt(
    attempt_id: int,
    payload: PayoutResolve,
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Settle a payout whose result was unknown, after checking the M-Pesa statement.
    outcome=success with the receipt number marks the supplier as paid.
    outcome=failed confirms nothing was sent and allows a new payout.
    """
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admin can resolve payout attempts")
    from app.services import payout_recovery
    a = payout_recovery.resolve(db, attempt_id, payload.outcome, current_user.name,
                                payload.note, payload.receipt)
    return {"success": True, "status": a.status, "reference": a.internal_reference}


# ── M-PESA B2C CALLBACKS (no auth — Safaricom calls these) ──────

@router.post("/mpesa/b2c/result")
async def mpesa_b2c_result(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Webhook endpoint for Safaricom B2C payout results.
    Safaricom calls this after a fisher payout (B2C) completes
    or fails. NO authentication — Safaricom doesn't send tokens.
    """
    try:
        callback_data = await request.json()
    except Exception:
        return {"ResultCode": 0, "ResultDesc": "Accepted"}

    handle_mpesa_b2c_callback(db, callback_data)

    return {"ResultCode": 0, "ResultDesc": "Accepted"}


@router.post("/mpesa/b2c/timeout")
async def mpesa_b2c_timeout(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Webhook for Safaricom B2C requests that time out before any
    result is returned. A timeout does not tell us whether the money moved,
    so the attempt is marked UNKNOWN (never failed) until an admin checks.
    """
    try:
        callback_data = await request.json()
    except Exception:
        return {"ResultCode": 0, "ResultDesc": "Accepted"}

    from app.services import payout_recovery
    payout_recovery.apply_timeout(db, callback_data)

    return {"ResultCode": 0, "ResultDesc": "Accepted"}


# ── ADMIN-INITIATED PAYMENT REQUEST ──────────────────────────────

class AdminPaymentRequest(BaseModel):
    phone_number: str

@router.post("/admin/request-payment/{order_id}")
async def admin_request_payment(
    order_id: int,
    payload: AdminPaymentRequest,
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Admin prompts a buyer to pay via STK Push — for orders already
    dispatched or delivered on trust (phone orders, WhatsApp orders,
    pay-on-delivery B2B customers), where the buyer hasn't completed
    their own payment yet.

    Unlike /payments/initiate, this does not require the order to be
    pending_payment — any unpaid order can be prompted here.
    """
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")

    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    txn = get_payment_by_order(db, order_id)
    if not txn:
        raise HTTPException(
            status_code=404,
            detail="No payment transaction found for this order"
        )

    if txn.payment_status == PaymentStatus.PAID:
        raise HTTPException(status_code=400, detail="Order is already paid")

    result = await initiate_stk_push(db, txn, payload.phone_number)
    return result

class ConfirmPaymentRequest(BaseModel):
    payment_method:    str  # cash, mpesa_manual, bank_transfer, card, credit_terms
    payment_reference: Optional[str] = None
    notes:             Optional[str] = None

@router.post("/admin/confirm-payment/{order_id}")
def admin_confirm_payment(
    order_id: int,
    payload:  ConfirmPaymentRequest,
    current_user = Depends(get_current_user),
    db: Session   = Depends(get_db),
):
    """
    Admin manually records that an order has been paid, through
    any channel — cash, bank transfer, card, manual M-Pesa entry,
    or credit/net terms. Creates the payment record if none exists.
    """
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")

    txn = confirm_payment_manually(
        db=db,
        order_id=order_id,
        confirmed_by=current_user.name,
        payment_method=payload.payment_method,
        payment_reference=payload.payment_reference,
        notes=payload.notes,
    )
    return {
        "success": True,
        "transaction_reference": txn.transaction_reference,
        "payment_status": txn.payment_status,
        "message": f"Payment recorded via {payload.payment_method}.",
    }


class ConfirmPayoutRequest(BaseModel):
    payout_method:    str = "cash"  # cash, mpesa_manual, bank_transfer
    payout_reference: Optional[str] = None
    notes:            Optional[str] = None

@router.post("/admin/confirm-payout/{order_id}")
def admin_confirm_payout(
    order_id: int,
    payload:  ConfirmPayoutRequest,
    current_user = Depends(get_current_user),
    db: Session   = Depends(get_db),
):
    """
    Admin manually records that a fisher/supplier payout already
    happened outside the automated B2C flow — cash paid in person
    at the same time as the sale, manual M-Pesa send, or bank
    transfer. Covers the real-world case where payout and payment
    collection happen together at point of sale, with the digital
    record only entered afterward.
    """
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")

    from app.services.payment_service import confirm_fisher_payout_manually

    txn = confirm_fisher_payout_manually(
        db=db,
        order_id=order_id,
        confirmed_by=current_user.name,
        payout_method=payload.payout_method,
        payout_reference=payload.payout_reference,
        notes=payload.notes,
    )
    return {
        "success": True,
        "payout_reference": txn.payout_reference,
        "payout_status": txn.payout_status,
        "message": f"Fisher payout recorded via {payload.payout_method}.",
    }


             # ── GET PAYMENT STATUS ────────────────────────────────────────

@router.get("/order/{order_id}")
def get_payment_status(
    order_id:    int,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """
    Get payment status for a specific order.
    Buyer checks if their payment went through.
    """
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if current_user.role != "admin" and order.buyer_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    txn = get_payment_by_order(db, order_id)
    if not txn:
        return {
            "order_id":       order_id,
            "order_status":   order.status,
            "payment_status": "no_payment_initiated",
        }

    return {
        "order_id":              order_id,
        "order_status":          order.status,
        "transaction_reference": txn.transaction_reference,
        "payment_status":        txn.payment_status,
        "payment_method":        txn.payment_method,
        "total_amount":          txn.total_amount,
        "currency":              txn.currency,
        "mpesa_receipt":         txn.mpesa_receipt_number,
        "paid_at":               txn.paid_at,
        "reserved_until":        order.reserved_until,
        "payout_status":         txn.payout_status,
    }


# ── MANUAL CONFIRM (admin) ────────────────────────────────────────

@router.post("/confirm")
def manual_confirm(
    payload:     ManualConfirmRequest,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """
    Admin manually confirms a payment.
    Used for: cash, bank transfer, institutional credit approval.

    Example:
    Hotel pays via bank transfer.
    Admin confirms receipt and marks order as paid.
    """
    if current_user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Only admin can manually confirm payments"
        )

    txn = confirm_payment_manually(
        db=             db,
        order_id=       payload.order_id,
        confirmed_by=   payload.confirmed_by or current_user.name,
        payment_method= payload.payment_method or "cash",
        notes=          payload.notes,
    )

    return {
        "success":               True,
        "transaction_reference": txn.transaction_reference,
        "payment_status":        txn.payment_status,
        "order_id":              txn.order_id,
        "total_amount":          txn.total_amount,
        "confirmed_by":          txn.confirmed_by,
        "paid_at":               txn.paid_at,
        "message":               f"Payment confirmed for order {payload.order_id}"
    }


# ── EXPIRE STALE RESERVATIONS (admin) ────────────────────────────

@router.post("/expire-check")
def run_expiry_check(
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """
    Check for and expire stale unpaid reservations.
    Admin triggers this manually for MVP.
    Phase 3: automated background task runs every 2 minutes.
    """
    if current_user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Only admin can run expiry check"
        )

    from app.services.checkout_service import expire_open_attempts
    attempts_expired, attempts_recon = expire_open_attempts(db)
    count = expire_stale_reservations(db)

    return {
        "success":         True,
        "expired_orders":  count,
        "expired_checkouts": attempts_expired,
        "checkouts_needing_reconciliation": attempts_recon,
        "message":         (f"{attempts_expired} checkout(s) and {count} older reservation(s) "
                            f"expired and stock released.")
    }

# ── FISHER PAYOUT (admin) ─────────────────────────────────────────

@router.post("/payout/{order_id}")
async def trigger_fisher_payout(
    order_id:    int,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """
    Admin triggers fisher payout after order is delivered.
    Sends B2C M-Pesa payment directly to fisher's phone.

    Requirements:
    - Order must be in DELIVERED status
    - Payment must be confirmed (PAID)
    - Fisher must have a phone number registered

    Example:
    Neptune Hotels confirms tuna delivery.
    Admin triggers payout — Bakari Usi receives KES 15,210 on his phone.
    """
    if current_user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Only admin can trigger fisher payouts"
        )

    result = await initiate_fisher_payout(
        db=       db,
        order_id= order_id,
        admin=    current_user.name,
    )

    return result

# ── KCB BUNI INTEGRATION ────────────────────────────────────────

@router.post("/kcb/validate")
async def kcb_validate(request: Request):
    """
    IPN Account validation endpoint (per KCB Buni spec).
    Called by KCB to validate account/reference before a
    Funds Transfer transaction proceeds.
    """
    payload = await request.json()
    print(f"KCB validation request: {payload}")

    # Basic validation — always accept for now since we don't
    # have KCB's exact account reference format yet
    return {
        "ResultCode": "0",
        "ResultDesc": "Accepted",
    }


@router.post("/kcb/confirm")
async def kcb_confirm(request: Request, db: Session = Depends(get_db)):
    """
    STK Callback endpoint (per KCB Buni spec).
    Called by KCB after an M-Pesa Express (STK Push) payment
    from a buyer completes — success or failure.
    """
    payload = await request.json()
    print(f"KCB STK callback received: {payload}")

    parsed = parse_kcb_callback(payload)

    if parsed["success"]:
        print(
            f"KCB payment SUCCESS: KES {parsed['amount']} from "
            f"{parsed['phone_number']}, receipt {parsed['mpesa_receipt']}"
        )
        # TODO: Match parsed['checkout_request_id'] or amount/phone
        # to a pending TradeReceivable, then call:
        # settlement_service.record_payment(db, receivable_id, ...)
    else:
        print(
            f"KCB payment FAILED: {parsed['result_desc']} "
            f"(code {parsed['result_code']})"
        )

    return {
        "ResultCode": "0",
        "ResultDesc": "Accepted",
    }


@router.post("/kcb/callback")
async def kcb_callback(request: Request):
    """
    B2C Funds Transfer callback endpoint (per KCB Buni spec).
    Called by KCB after MarineCatch's payout to a supplier/
    fisher via bank transfer completes. This is where we
    match to a SupplierPayment and call record_supplier_payout().
    """
    payload = await request.json()
    print(f"KCB callback received: {payload}")

    parsed = parse_kcb_callback(payload)

    # TODO: Match parsed['reference'] to a SupplierPayment
    # and call settlement_service.record_supplier_payout()

    return {
        "ResultCode": "0",
        "ResultDesc": "Received",
    }