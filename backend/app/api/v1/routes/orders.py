# app/api/v1/routes/orders.py
#
# WHY THIS FILE EXISTS:
# HTTP layer for all order operations.
# Thin layer — validates input, calls order_service, returns response.
# No business logic lives here.
#
# Public endpoints: none — all orders require login
#
# Protected endpoints:
#   POST   /orders/                        → place an order
#   GET    /orders/me                      → buyer sees their orders
#   GET    /orders/{order_id}              → get single order
#   POST   /orders/{order_id}/cancel       → cancel an order
#   POST   /orders/{order_id}/confirm      → admin confirms order
#   PATCH  /orders/{order_id}/status       → admin updates status

import re

from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Query, HTTPException, Header, Request
from sqlalchemy.orm import Session
from typing import Optional, List
from pydantic import BaseModel, Field

from app.database.connection import get_db
from app.api.v1.routes.users import get_current_user
from app.models.order import OrderStatus
from app.services import payment_terms
from app.services.order_service import (
    place_order,
    get_order,
    get_orders_by_buyer,
    get_orders_by_lot,
    cancel_order,
    confirm_order,
    update_order_status,
)
from app.services.tracking_rate_limit import (
    _client_ip,
    is_locked_out,
    record_attempt,
)

# Same generic response for "no such order" and "phone doesn't match" —
# a distinct 404 vs 403 would let a script confirm which order_ids are
# real without ever knowing the right phone number.
_TRACKING_MISMATCH = HTTPException(
    status_code=404,
    detail="We couldn't find an order matching that order number and phone number. "
           "Please check both and try again.",
)


def _normalize_phone(raw: str) -> str:
    """Digits only, last 9 — the subscriber number without a country
    code or leading 0, which is how both 2547XXXXXXXX and 07XXXXXXXX
    end up comparable."""
    digits = re.sub(r"\D", "", raw or "")
    return digits[-9:] if len(digits) >= 9 else digits

router = APIRouter(prefix="/orders", tags=["Orders"])


# ── PUBLIC TRACKING (no auth) ───────────────────────────────────

@router.get("/track/{order_id}")
def track_order_public(
    order_id: int,
    request:  Request,
    phone:    str = Query(..., description="Phone number used for the order"),
    db:       Session = Depends(get_db),
):
    """
    Public order tracking — no login required.
    Customer provides order ID + their phone number to verify identity.
    Used by ad-driven customers who haven't registered yet.

    Deliberately gives the same 404 whether the order_id doesn't exist
    or the phone just doesn't match (see _TRACKING_MISMATCH), and is
    rate-limited per IP / per (IP, order_id) — see tracking_rate_limit.
    """
    from app.models.order import Order
    from app.models.user import User
    from app.models.transport_job import TransportJob
    from app.models.custody_event import CustodyEvent
    from app.models.obligation import Obligation
    from app.models.payment import PaymentTransaction, PaymentStatus, PaymentDirection
    from app.services.order_rules import tracking_payment_status
    from sqlalchemy import func

    ip = _client_ip(request)

    if is_locked_out(db, ip, order_id):
        raise HTTPException(
            status_code=429,
            detail="Too many attempts. Please wait a while before trying again.",
        )

    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        record_attempt(db, ip, order_id, success=False)
        raise _TRACKING_MISMATCH

    buyer = db.query(User).filter(User.id == order.buyer_id).first()
    given = _normalize_phone(phone)
    actual = _normalize_phone(buyer.phone) if buyer and buyer.phone else ""
    if not given or not actual or given != actual:
        record_attempt(db, ip, order_id, success=False)
        raise _TRACKING_MISMATCH

    record_attempt(db, ip, order_id, success=True)

    # Get transport jobs for this order
    jobs = db.query(TransportJob).filter(
        TransportJob.order_id == order_id
    ).order_by(TransportJob.sequence_number.asc()).all()

    # Get custody events
    custody = db.query(CustodyEvent).join(
        TransportJob, CustodyEvent.transport_job_id == TransportJob.id
    ).filter(TransportJob.order_id == order_id).order_by(
        CustodyEvent.event_at.asc()
    ).all() if jobs else []

    # Payment status comes from the ledger and the money actually received,
    # not from the old hand-entered receivables table.
    sale = db.query(Obligation).filter(
        Obligation.order_id == order_id, Obligation.basis == "sale",
        Obligation.status != "cancelled").first()
    paid_total = db.query(func.coalesce(func.sum(PaymentTransaction.total_amount), 0)).filter(
        PaymentTransaction.order_id == order_id,
        PaymentTransaction.payment_direction == PaymentDirection.INBOUND,
        PaymentTransaction.payment_status == PaymentStatus.PAID).scalar()

    status_timeline = {
        "pending_payment": 1, "confirmed": 2, "preparing": 3,
        "dispatched": 4, "delivered": 5, "completed": 6,
    }
    current_step = status_timeline.get(order.status.value, 1)

    return {
        "order_id":     order.id,
        "species":      order.species,
        "quantity_kg":  order.quantity_kg,
        "total_kes":    order.total_kes,
        "status":       order.status.value,
        "current_step": current_step,
        "delivery_address": order.delivery_address,
        "created_at":   order.created_at,
        "payment_status": tracking_payment_status(
            order.status, sale.status if sale else None, float(paid_total or 0), order.total_kes),
        "jobs": [
            {
                "job_type":    j.job_type,
                "pickup":      j.pickup_location,
                "destination": j.destination_location,
                "status":      j.status,
                "scheduled_departure": j.scheduled_departure,
                "actual_arrival": j.actual_arrival,
            } for j in jobs
        ],
        "timeline": [
            {
                "event": c.event_type,
                "location": c.location,
                "at": c.event_at,
            } for c in custody
        ],
    }

class OrderCreate(BaseModel):
    lot_id:           int
    quantity_kg:      float = Field(gt=0)
    delivery_address: Optional[str] = None
    notes:            Optional[str] = None


class StatusUpdate(BaseModel):
    status:     str
    updated_by: Optional[str] = None
    # Needed to confirm a large unpaid order, e.g. "50% deposit received, ref ABC"
    prepayment_override_reason: Optional[str] = None


# ── PLACE ORDER ───────────────────────────────────────────────────

@router.post("/", status_code=201)
def api_place_order(
    payload:      OrderCreate,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """
    Buyer places an order against an inventory lot.
    Any registered user can place an order.

    What happens:
    - Stock reserved immediately
    - Full price breakdown calculated
    - Order created with status PENDING_PAYMENT
    - Awaits admin confirmation until M-Pesa live (Phase 2)

    Example:
    Neptune Hotels orders 20kg tuna from Bakari's lot.
    """
    order = place_order(
        db=               db,
        buyer_id=         current_user.id,
        lot_id=           payload.lot_id,
        quantity_kg=      payload.quantity_kg,
        delivery_address= payload.delivery_address,
        notes=            payload.notes,
    )

    return {
        "success":          True,
        "order_id":         order.id,
        "lot_id":           order.lot_id,
        "species":          order.species,
        "quantity_kg":      order.quantity_kg,
        "price_per_kg":     order.price_per_kg,
        "total_kes":        order.total_kes,
        "platform_fee_kes": order.platform_fee_kes,
        "net_to_fisher_kes":order.net_to_fisher_kes,
        "status":           order.status,
        "payment_options":  payment_terms.payment_options(
            order.total_kes, current_user.requires_prepayment, current_user.payment_terms_days),
        "message":          (
            f"Order placed successfully. "
            f"{order.quantity_kg}kg {order.species} reserved. "
            f"Total: KES {order.total_kes}. "
            f"Awaiting payment confirmation. "
            + payment_terms.order_terms_text(
                order.total_kes, current_user.requires_prepayment,
                current_user.payment_terms_days)
        )
    }


class CartItem(BaseModel):
    lot_id: int
    quantity_kg: float

class CartQuote(BaseModel):
    items: List[CartItem]


class CartCheckout(BaseModel):
    items: List[CartItem]
    delivery_address: str
    notes: Optional[str] = None
    phone_number: Optional[str] = None
    payment_timing: str = "pay_now"
    # "pay_now"          — STK Push fired immediately at checkout
    # "pay_on_delivery"  — orders created unpaid; admin uses
    #                      Request Payment once order is delivered

@router.post("/cart-quote")
def cart_quote(
    payload: CartQuote,
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Price a cart for the signed-in buyer without creating anything.
    Shows each line's price and tier, and for an approved wholesale buyer
    how much more is needed for wholesale pricing (basket.shortfall_kes).
    """
    from app.services import pricing_service
    cart_lines = pricing_service.load_cart_lots(db, payload.items)
    priced = pricing_service.price_cart(db, current_user.id, cart_lines)
    from app.services.payment_terms import payment_options
    return {
        "basket": priced["basket"],
        "combined_total_kes": priced["combined_total_kes"],
        "payment_options": payment_options(
            priced["combined_total_kes"],
            current_user.requires_prepayment, current_user.payment_terms_days),
        "lines": [
            {
                "lot_id": ln["lot"].id,
                "lot_number": ln["lot"].lot_number,
                "species": ln["lot"].species,
                "quantity_kg": ln["quantity_kg"],
                "price_tier": ln["tier"],
                "price_per_kg": ln["quote"]["price_per_kg"],
                "total_kes": ln["quote"]["totals"]["total_buyer_pays_kes"],
                "wholesale": ln["quote"].get("wholesale"),
            }
            for ln in priced["lines"]
        ],
    }


@router.post("/checkout-cart", status_code=201)
async def checkout_cart(
    payload: CartCheckout,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Buyer checks out multiple lots in one pass: one STK Push for the
    combined total, but one Order + one PaymentTransaction per lot
    underneath, since each lot may belong to a different fisher.

    The whole cart is validated first. The checkout attempt, every order and
    every stock reservation are then saved in ONE transaction, so a problem on
    any line leaves nothing behind. The stock is held for 15 minutes; if the
    M-Pesa request fails or the buyer walks away, it is released automatically.
    Sending the same Idempotency-Key (or the same cart within 3 minutes)
    returns the first result instead of creating a second checkout.
    """
    from sqlalchemy.exc import IntegrityError
    from app.models.checkout_attempt import CheckoutAttempt
    from app.models.order import Order
    from app.models.payment import PaymentMethod, PaymentChannel, PaymentStatus
    from app.services import pricing_service
    from app.services import checkout_service as cks
    from app.services import checkout_states as cs
    from app.services.payment_service import create_payment_transaction, generate_transaction_reference
    from app.services.mpesa_service import stk_push

    # ── 1. Validate everything before anything is saved ──────────
    if not payload.items:
        raise HTTPException(status_code=400, detail="Cart is empty")
    if payload.payment_timing not in ("pay_now", "pay_on_delivery"):
        raise HTTPException(status_code=400, detail="payment_timing must be pay_now or pay_on_delivery")
    if any(i.quantity_kg is None or i.quantity_kg <= 0 for i in payload.items):
        raise HTTPException(status_code=400, detail="Every quantity must be above 0 kg")

    phone = cs.normalize_phone(payload.phone_number)
    if payload.payment_timing == "pay_now" and not phone:
        raise HTTPException(
            status_code=400,
            detail="A valid M-Pesa number is required to pay now (07XXXXXXXX or 254XXXXXXXXX)")
    if payload.phone_number and not phone:
        raise HTTPException(status_code=400, detail="That phone number is not valid")

    # stock, minimum kg, basket value: a problem on any line stops checkout here
    cart_lines = pricing_service.load_cart_lots(db, payload.items)
    priced = pricing_service.price_cart(db, current_user.id, cart_lines)
    tiers = [ln["tier"] for ln in priced["lines"]]

    from app.services.payment_terms import payment_options
    options = payment_options(
        priced["combined_total_kes"],
        current_user.requires_prepayment, current_user.payment_terms_days)
    if payload.payment_timing == "pay_on_delivery" and not options["pay_on_delivery"]:
        raise HTTPException(status_code=400, detail=options["reason"])

    # ── 2. Same checkout sent twice? ──────────────────────────────
    fp = cs.fingerprint(payload.items, payload.payment_timing, current_user.id)
    existing = cks.find_existing(db, current_user.id, idempotency_key, fp)
    if existing:
        return _replay_checkout(db, existing)

    # ── 3. Attempt + orders + reservations in one transaction ─────
    now = datetime.now(timezone.utc)
    pay_now = payload.payment_timing == "pay_now"
    expires = now + timedelta(minutes=cks.CART_HOLD_MINUTES) if pay_now else None
    reference = generate_transaction_reference(db).replace("MC-PAY-", "MC-CART-")

    attempt = CheckoutAttempt(
        reference=reference, buyer_id=current_user.id,
        payment_timing=payload.payment_timing, phone_number=phone,
        cart_fingerprint=fp, idempotency_key=idempotency_key,
        expires_at=expires, status=cs.CREATED)
    try:
        db.add(attempt)
        db.flush()
        orders = []
        # lowest lot id first, so two carts that share lots lock them in the same order
        for item, tier in sorted(zip(payload.items, tiers), key=lambda x: x[0].lot_id):
            orders.append(place_order(
                db=db, buyer_id=current_user.id, lot_id=item.lot_id,
                quantity_kg=item.quantity_kg, delivery_address=payload.delivery_address,
                notes=payload.notes, tier=tier, commit=False,
                checkout_attempt_id=attempt.id, reserved_until=expires))
        combined_total = sum(o.total_kes for o in orders)
        attempt.amount_kes = round(combined_total, 2)
        attempt.stk_amount_kes = int(round(combined_total))
        cks.move(attempt, cs.RESERVED)
        db.commit()
    except IntegrityError:
        db.rollback()
        again = cks.find_existing(db, current_user.id, idempotency_key, fp)
        if again:
            return _replay_checkout(db, again)
        raise
    except Exception:
        db.rollback()
        raise

    # ── 4a. Pay on delivery: record the unpaid payments, done ─────
    if not pay_now:
        try:
            for order in orders:
                txn = create_payment_transaction(
                    db=db, order=order, payment_method=PaymentMethod.MPESA_STK,
                    payment_channel=PaymentChannel.MPESA,
                    payer_user_id=current_user.id,
                    manage_reservation=False, commit=False)
                if phone:
                    txn.mpesa_phone_number = phone
            db.commit()
        except Exception as e:
            db.rollback()
            cks.release_attempt(db, attempt, cs.FAILED, f"Could not record payments: {e}")
            raise HTTPException(status_code=500, detail="Could not complete checkout. Nothing was reserved. Please try again.")
        return {
            "success": True,
            "order_ids": [o.id for o in orders],
            "combined_total_kes": combined_total,
            "checkout_reference": attempt.reference,
            "payment_timing": "pay_on_delivery",
            "message": (
                f"Order placed for KES {combined_total:,.0f}. "
                f"Payment will be collected on delivery."
            ),
        }

    # ── 4b. Pay now: payment records first, then the M-Pesa request ─
    try:
        txns = []
        for order in orders:
            txns.append(create_payment_transaction(
                db=db, order=order, payment_method=PaymentMethod.MPESA_STK,
                payment_channel=PaymentChannel.MPESA,
                payer_user_id=current_user.id,
                manage_reservation=False, commit=False))
        cks.move(attempt, cs.STK_INITIATED)
        db.commit()
    except Exception as e:
        db.rollback()
        cks.release_attempt(db, attempt, cs.FAILED, f"Could not record payments: {e}")
        raise HTTPException(status_code=500, detail="Could not complete checkout. Nothing was reserved. Please try again.")

    try:
        response = await stk_push(
            phone_number=phone,
            amount=attempt.stk_amount_kes,
            transaction_reference=attempt.reference,
            description=f"MarineCatch order — {len(orders)} item(s)",
        )
        if not response.get("CheckoutRequestID"):
            raise RuntimeError(f"No CheckoutRequestID in the M-Pesa response: {response}")
    except Exception as e:
        db.rollback()
        cks.release_attempt(db, attempt, cs.FAILED, f"STK Push failed: {e}")
        if type(e).__name__ in ("TimeoutException", "ReadTimeout", "ConnectTimeout", "TimeoutError"):
            # we cannot tell whether the prompt reached the phone
            cks.move(attempt, cs.RECON)
            db.commit()
        raise HTTPException(
            status_code=502,
            detail="We could not start the M-Pesa payment. Your items were released. Please try again.")

    checkout_id = response.get("CheckoutRequestID")
    merchant_id = response.get("MerchantRequestID")
    for txn in txns:
        txn.checkout_request_id = checkout_id
        txn.merchant_request_id = merchant_id
        txn.mpesa_phone_number  = phone
        txn.payment_status      = PaymentStatus.PROCESSING
    attempt.checkout_request_id = checkout_id
    attempt.merchant_request_id = merchant_id
    cks.move(attempt, cs.AWAITING_PAYMENT)
    db.commit()

    return {
        "success": True,
        "order_ids": [o.id for o in orders],
        "combined_total_kes": combined_total,
        "checkout_request_id": checkout_id,
        "checkout_reference": attempt.reference,
        "payment_timing": "pay_now",
        "message": f"STK Push sent to {payload.phone_number} for KES {combined_total:,.0f}. Enter your PIN to complete payment.",
    }


def _replay_checkout(db, attempt):
    """The answer to a checkout that was already made: no second order, no second hold."""
    from app.models.order import Order
    from app.services import checkout_states as cs
    if attempt.status in (cs.FAILED, cs.EXPIRED):
        raise HTTPException(
            status_code=409,
            detail="That checkout did not go through and its items were released. Please start a new checkout.")
    ids = [r[0] for r in db.query(Order.id).filter(
        Order.checkout_attempt_id == attempt.id).order_by(Order.id).all()]
    return {
        "success": True,
        "replayed": True,
        "order_ids": ids,
        "combined_total_kes": float(attempt.amount_kes),
        "checkout_request_id": attempt.checkout_request_id,
        "checkout_reference": attempt.reference,
        "payment_timing": attempt.payment_timing,
        "status": attempt.status,
        "message": "This checkout was already placed. No second order was created.",
    }

# ── MY ORDERS ─────────────────────────────────────────────────────

@router.get("/me")
def api_get_my_orders(
    status:      Optional[str] = Query(None),
    skip:        int           = Query(0, ge=0),
    limit:       int           = Query(20, le=100),
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """
    Logged-in buyer sees all their orders.
    Optionally filter by status.
    """
    orders = get_orders_by_buyer(
        db,
        buyer_id= current_user.id,
        status=   status,
        skip=     skip,
        limit=    limit,
    )

    return {
        "buyer":       current_user.name,
        "total_orders": len(orders),
        "orders": [
            {
                "order_id":     o.id,
                "lot_id":       o.lot_id,
                "species":      o.species,
                "quantity_kg":  o.quantity_kg,
                "total_kes":    o.total_kes,
                "status":       o.status,
                "landing_site": o.landing_site,
                "created_at":   o.created_at,
            }
            for o in orders
        ]
    }


# ── SINGLE ORDER ──────────────────────────────────────────────────

@router.get("/{order_id}")
def api_get_order(
    order_id:    int,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """
    Get full details of one order.
    Buyer can only see their own orders.
    Admin can see all orders.
    """
    order = get_order(db, order_id)

    # Security: buyer can only see their own orders
    if current_user.role != "admin" and order.buyer_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only view your own orders"
        )

    return {
        "order_id":          order.id,
        "lot_id":            order.lot_id,
        "species":           order.species,
        "landing_site":      order.landing_site,
        "quantity_kg":       order.quantity_kg,
        "price_per_kg":      order.price_per_kg,
        "total_kes":         order.total_kes,
        "platform_fee_kes":  order.platform_fee_kes,
        "net_to_fisher_kes": order.net_to_fisher_kes,
        "commission_rate":   order.commission_rate,
        "price_tier":        order.price_tier,
        "delivery_address":  order.delivery_address,
        "status":            order.status,
        "order_type":        order.order_type,
        "notes":             order.notes,
        "created_at":        order.created_at,
        "updated_at":        order.updated_at,
        "updated_by":        order.updated_by,
    }


# ── CANCEL ORDER ──────────────────────────────────────────────────

@router.post("/{order_id}/cancel")
def api_cancel_order(
    order_id:    int,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """
    Cancel an order and release reserved stock.
    Buyer can cancel their own order.
    Admin can cancel any order.
    Not allowed once order is dispatched.
    """
    order = get_order(db, order_id)

    # Security: buyer can only cancel their own orders
    if current_user.role != "admin" and order.buyer_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only cancel your own orders"
        )

    order = cancel_order(
        db=           db,
        order_id=     order_id,
        cancelled_by= current_user.name,
    )

    return {
        "success":    True,
        "order_id":   order.id,
        "status":     order.status,
        "message":    f"Order {order.id} cancelled. Stock released back to available."
    }


# ── CONFIRM ORDER (admin) ─────────────────────────────────────────

@router.post("/{order_id}/confirm")
def api_confirm_order(
    order_id:    int,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """
    Admin confirms order after verifying payment received.
    In Phase 2 this will be triggered by M-Pesa webhook automatically.
    """
    if current_user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Only admin can confirm orders"
        )

    order = confirm_order(
        db=           db,
        order_id=     order_id,
        confirmed_by= current_user.name,
    )

    return {
        "success":  True,
        "order_id": order.id,
        "status":   order.status,
        "message":  f"Order {order.id} confirmed by {current_user.name}"
    }


# ── UPDATE STATUS (admin) ─────────────────────────────────────────

@router.patch("/{order_id}/status")
async def api_update_status(
    order_id:    int,
    payload:     StatusUpdate,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """
    Admin moves order through lifecycle.
    CONFIRMED → PREPARING → DISPATCHED → DELIVERED → COMPLETED

    Validates transitions — cannot skip stages.
    """
    if current_user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Only admin can update order status"
        )

    try:
        new_status = OrderStatus(payload.status)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status: {payload.status}"
        )

    if new_status == OrderStatus.CONFIRMED:
        from app.models.order import Order as _Order
        from app.models.user import User as _User
        cur = db.query(_Order).filter(_Order.id == order_id).first()
        if cur is not None:
            buyer0 = db.query(_User).filter(_User.id == cur.buyer_id).first()
            problem = payment_terms.confirm_gate(
                cur.status, cur.total_kes,
                getattr(buyer0, "requires_prepayment", True),
                getattr(buyer0, "payment_terms_days", 0),
                payload.prepayment_override_reason)
            if problem:
                raise HTTPException(status_code=409, detail=problem)

    order = update_order_status(
        db=         db,
        order_id=   order_id,
        new_status= new_status,
        updated_by= payload.updated_by or current_user.name,
    )

    if new_status == OrderStatus.CONFIRMED and payload.prepayment_override_reason:
        note = (f"[Confirmed without full prepayment by {current_user.name}: "
                f"{payload.prepayment_override_reason.strip()}]")
        order.notes = (order.notes + "\n" if order.notes else "") + note
        db.commit()

    # Send WhatsApp notification to buyer
    try:
        from app.services.whatsapp_service import send_text
        from app.models.user import User as UserModel

        buyer = db.query(UserModel).filter(UserModel.id == order.buyer_id).first()
        if buyer and buyer.phone:
            status_messages = {
                "confirmed": (
                    f"✅ *Order Confirmed*\n\n"
                    f"Your order #{order.id} for {order.quantity_kg}kg "
                    f"{order.species} has been confirmed.\n\n"
                    f"Track your order: https://marinecatchafrica.com/track\n"
                    f"MarineCatch Africa 🐟"
                ),
                "preparing": (
                    f"🔧 *Order Being Prepared*\n\n"
                    f"Order #{order.id} — {order.quantity_kg}kg {order.species}\n"
                    f"is being prepared for dispatch.\n\n"
                    f"Track your order: https://marinecatchafrica.com/track\n"
                    f"MarineCatch Africa 🐟"
                ),
                "dispatched": (
                    f"🚚 *Order Dispatched*\n\n"
                    f"Order #{order.id} — {order.quantity_kg}kg {order.species}\n"
                    f"is on its way to you.\n\n"
                    f"Track your order: https://marinecatchafrica.com/track\n"
                    f"MarineCatch Africa 🐟"
                ),
                "delivered": (
                    f"📦 *Order Delivered*\n\n"
                    f"Order #{order.id} — {order.quantity_kg}kg {order.species}\n"
                    f"has been delivered. Thank you for choosing MarineCatch!\n\n"
                    f"MarineCatch Africa 🐟"
                ),
                "completed": (
                    f"✅ *Order Completed*\n\n"
                    f"Order #{order.id} is now complete.\n"
                    f"Thank you for your business!\n\n"
                    f"MarineCatch Africa 🐟"
                ),
                "cancelled": (
                    f"❌ *Order Cancelled*\n\n"
                    f"Order #{order.id} has been cancelled.\n"
                    f"Contact us if you have questions.\n\n"
                    f"MarineCatch Africa 🐟"
                ),
            }
            message = status_messages.get(order.status.value)
            if message:
                await send_text(buyer.phone, message)
    except Exception as e:
        # Don't fail the status update if WhatsApp notification fails
        print(f"WhatsApp notification failed: {e}")

    return {
        "success":  True,
        "order_id": order.id,
        "status":   order.status,
        "message":  f"Order {order.id} updated to {order.status.value}"
    }

# ── ORDERS BY LOT (admin/fisher) ──────────────────────────────────

@router.get("/lot/{lot_id}")
def api_get_orders_by_lot(
    lot_id:      int,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """
    All orders against a specific lot.
    Used by admin and fisher to track sales.
    """
    orders = get_orders_by_lot(db, lot_id)

    return {
        "lot_id":       lot_id,
        "total_orders": len(orders),
        "orders": [
            {
                "order_id":    o.id,
                "buyer_id":    o.buyer_id,
                "quantity_kg": o.quantity_kg,
                "total_kes":   o.total_kes,
                "status":      o.status,
                "created_at":  o.created_at,
            }
            for o in orders
        ]
    }
    # ── LIST ALL ORDERS (admin) ───────────────────────────────────────

@router.get("/admin/all")
def api_list_all_orders(
    skip:  int = Query(0, ge=0),
    limit: int = Query(50, le=200),
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """List all orders for admin dashboard."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")

    from app.models.order import Order
    from app.models.user import User

    orders = db.query(Order).order_by(
        Order.created_at.desc()
    ).offset(skip).limit(limit).all()

    result = []
    for order in orders:
        buyer = db.query(User).filter(User.id == order.buyer_id).first()
        result.append({
            "order_id":      order.id,
            "species":       order.species,
            "quantity_kg":   order.quantity_kg,
            "total_kes":     order.total_kes,
            "price_per_kg":  order.price_per_kg,
            "price_tier":    order.price_tier,
            "status":        order.status.value,
            "order_type":    order.order_type.value if order.order_type else None,
            "buyer_name":    buyer.name if buyer else None,
            "lpo_reference": order.lpo_reference,
            "created_at":    order.created_at,
        })

    return {"total": len(result), "orders": result}

@router.get("/admin/summary")
def orders_summary(
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """
    Real aggregate order stats for the admin dashboard.
    Not paginated — actual totals, not a page count.
    """
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")

    from app.models.order import Order, OrderStatus
    from sqlalchemy import func
    from datetime import datetime, timezone

    UNPAID = [OrderStatus.PENDING_PAYMENT, OrderStatus.CANCELLED, OrderStatus.PAYMENT_FAILED]

    total_orders = db.query(func.count(Order.id)).scalar() or 0

    total_revenue = db.query(func.sum(Order.total_kes)).filter(
        ~Order.status.in_(UNPAID)
    ).scalar() or 0

    pending_count = db.query(func.count(Order.id)).filter(
        Order.status == OrderStatus.PENDING_PAYMENT
    ).scalar() or 0

    today = datetime.now(timezone.utc).date()
    today_orders = db.query(func.count(Order.id)).filter(
        func.date(Order.created_at) == today
    ).scalar() or 0

    today_revenue = db.query(func.sum(Order.total_kes)).filter(
        func.date(Order.created_at) == today,
        ~Order.status.in_(UNPAID)
    ).scalar() or 0

    return {
        "total_orders":          total_orders,
        "total_revenue_kes":     round(total_revenue, 0),
        "pending_payment_count": pending_count,
        "today_orders":          today_orders,
        "today_revenue_kes":     round(today_revenue, 0),
    }