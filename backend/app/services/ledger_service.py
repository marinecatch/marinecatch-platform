"""
Keeps obligations and allocations in step with orders and payments.

sync_order_ledger is safe to run any number of times: it only adds
what is missing, so the same function serves live events and backfill.
"""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.obligation import Obligation, Allocation
from app.models.order import Order
from app.models.inventory_lot import InventoryLot
from app.models.payment import PaymentTransaction, PaymentDirection
from app.services.score_service import refresh_scores_safely
from app.services.settlement_rules import (
    plan_order_ledger, obligation_status, money,
    purchase_due_days, check_settlement_amount,
)

logger = logging.getLogger(__name__)

PARTIES = {
    "sale":           ("receivable", "R", "buyer_id"),
    "supplier_share": ("payable",    "P", "fisherman_id"),
}

def _due_date(basis, order):
    """A sale falls due after the order's payment terms (0 days = on delivery)."""
    if basis != "sale":
        return None
    return datetime.now(timezone.utc) + timedelta(days=order.payment_terms_days or 0)

def sync_order_ledger(db: Session, order_id: int) -> None:
    """Write what is missing for one order. Does not commit."""
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        return

    existing = {
        o.basis: o for o in db.query(Obligation).filter(
            Obligation.order_id == order_id,
            Obligation.status != "cancelled",
        ).all()
    }

    # A cancelled sale voids debts that no money has touched
    if getattr(order.status, "value", order.status) in ("cancelled", "refunded"):
        for ob in existing.values():
            if ob.status == "open":
                ob.status = "cancelled"
        db.flush()
        return

    lot = db.query(InventoryLot).filter(InventoryLot.id == order.lot_id).first()
    payments = db.query(PaymentTransaction).filter(
        PaymentTransaction.order_id == order_id,
        PaymentTransaction.payment_direction == PaymentDirection.INBOUND,
    ).order_by(PaymentTransaction.id).all()

    plan = plan_order_ledger(
        order.status, order.total_kes, order.net_to_fisher_kes,
        lot.ownership_type if lot else None, payments,
    )

    for basis, (amount, allocations) in plan.items():
        kind, letter, party = PARTIES[basis]
        ob = existing.get(basis)
        if not ob:
            if not getattr(order, party):
                continue
            ob = Obligation(
                reference=f"MC-OB-{order.id}-{letter}",
                kind=kind, basis=basis,
                counterparty_user_id=getattr(order, party),
                order_id=order.id, lot_id=order.lot_id,
                amount=amount, status="open",
                due_date=_due_date(basis, order),
            )
            db.add(ob)
            db.flush()

        done = {
            a.payment_transaction_id: a.amount for a in
            db.query(Allocation).filter(Allocation.obligation_id == ob.id).all()
        }
        for payment_id, part in allocations:
            part = min(part, ob.amount - sum(done.values()))
            if payment_id not in done and part > 0:
                db.add(Allocation(obligation_id=ob.id,
                                  payment_transaction_id=payment_id, amount=part))
                done[payment_id] = part

        ob.status = obligation_status(ob.amount, sum(done.values()))
        db.flush()


def sync_ledger_safely(db: Session, order_id: int) -> None:
    """
    Call after a payment or order change has been committed.
    A ledger error is logged, never raised: it must not fail a payment.
    The backfill script repairs anything missed.
    """
    if not order_id:
        return
    try:
        sync_order_ledger(db, order_id)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Ledger sync failed for order %s", order_id)
        return

    try:
        order = db.query(Order).filter(Order.id == order_id).first()
        if order:
            refresh_scores_safely(db, [order.buyer_id, order.fisherman_id])
    except Exception:
        db.rollback()
        logger.exception("Score refresh failed for order %s", order_id)

       

# ── STOCK PURCHASES ───────────────────────────────────────────────

def record_stock_purchase(db: Session, lot, supplier_id: int, terms: str):
    """
    MarineCatch bought this lot and has not fully paid the supplier yet:
    record what is owed. Returns None when it was paid at purchase.
    """
    days = purchase_due_days(terms)
    owned = getattr(lot.ownership_type, "value", lot.ownership_type) == "marinecatch_owned"
    if days is None or not owned or not lot.purchase_price_per_kg:
        return None

    ob = Obligation(
        reference=f"MC-OB-L{lot.id}-P",
        kind="payable", basis="stock_purchase",
        counterparty_user_id=supplier_id, lot_id=lot.id,
        amount=money(lot.weight_kg * lot.purchase_price_per_kg),
        due_date=datetime.now(timezone.utc) + timedelta(days=days),
        status="open",
    )
    db.add(ob)
    db.commit()
    db.refresh(ob)
    return ob


def allocated_total(db: Session, obligation_id: int):
    return money(db.query(func.coalesce(func.sum(Allocation.amount), 0)).filter(
        Allocation.obligation_id == obligation_id).scalar())


def pay_obligation(db: Session, obligation_id: int, amount, method: str,
                   reference, confirmed_by: str, notes=None):
    """
    Record a payment MarineCatch made to a supplier for a stock purchase.
    Part payments are fine; paying more than is owed is refused.
    """
    # Imported here: payment_service imports this module
    from app.models.payment import (
        PaymentTransaction, PaymentStatus, PaymentDirection, PaymentPurpose,
        PaymentChannel, PaymentMethod, PayoutStatus,
    )
    from app.services.payment_service import generate_transaction_reference

    methods = {
        "cash":          (PaymentMethod.CASH, PaymentChannel.CASH),
        "mpesa_manual":  (PaymentMethod.MPESA_PAYBILL, PaymentChannel.MPESA),
        "bank_transfer": (PaymentMethod.BANK_TRANSFER, PaymentChannel.BANK),
    }
    if method not in methods:
        raise ValueError("Invalid payment_method. Use one of: " + ", ".join(methods))

    # Lock the row so two admins cannot pay the same debt at once
    ob = db.query(Obligation).filter(
        Obligation.id == obligation_id).with_for_update().first()
    if not ob:
        raise LookupError("Obligation not found")
    if ob.kind != "payable" or ob.basis != "stock_purchase":
        raise ValueError("Only stock purchases are paid here. Sale and supplier "
                         "share payments are recorded through orders.")
    if ob.status in ("paid", "cancelled"):
        raise ValueError(f"This obligation is already {ob.status}")

    value = check_settlement_amount(amount, ob.amount - allocated_total(db, ob.id))
    pm, pc = methods[method]

    txn = PaymentTransaction(
        transaction_reference=generate_transaction_reference(db),
        order_id=None,
        payee_user_id=ob.counterparty_user_id,
        payment_direction=PaymentDirection.OUTBOUND,
        payment_purpose=PaymentPurpose.FISHER_PAYOUT,
        payment_channel=pc, payment_method=pm,
        currency="KES", exchange_rate=1.0,
        total_amount=float(value),
        payment_status=PaymentStatus.PAID,
        payout_status=PayoutStatus.NOT_APPLICABLE,
        bank_reference=reference, confirmed_by=confirmed_by,
        paid_at=datetime.now(timezone.utc),
        notes=notes or f"Stock purchase {ob.reference}",
        country="KE",
    )
    db.add(txn)
    db.flush()
    db.add(Allocation(obligation_id=ob.id, payment_transaction_id=txn.id, amount=value))
    db.flush()
    ob.status = obligation_status(ob.amount, allocated_total(db, ob.id))
    db.commit()
    db.refresh(ob)
    refresh_scores_safely(db, [ob.counterparty_user_id])
    return ob, txn

# ── CHECK AND REPAIR ──────────────────────────────────────────────

def check_ledger(db: Session, repair: bool = False, limit: int = 1000) -> dict:
    """
    Compare every order's obligations and allocations with what its payments
    say they should be. With repair=True, fix what running the ledger sync
    again can fix (missing debts, missing allocations, wrong status).
    Differences in amounts need a person and are only reported.
    """
    from decimal import Decimal
    from app.services.ledger_check import compare_order, repairable

    orders = db.query(Order).order_by(Order.id.desc()).limit(limit).all()
    report, fixed = [], 0
    for order in orders:
        lot = db.query(InventoryLot).filter(InventoryLot.id == order.lot_id).first()
        payments = db.query(PaymentTransaction).filter(
            PaymentTransaction.order_id == order.id,
            PaymentTransaction.payment_direction == PaymentDirection.INBOUND,
        ).order_by(PaymentTransaction.id).all()
        expected = plan_order_ledger(
            order.status, order.total_kes, order.net_to_fisher_kes,
            lot.ownership_type if lot else None, payments)

        actual = {}
        for ob in db.query(Obligation).filter(
                Obligation.order_id == order.id, Obligation.status != "cancelled").all():
            alloc = db.query(func.coalesce(func.sum(Allocation.amount), 0)).filter(
                Allocation.obligation_id == ob.id).scalar()
            actual[ob.basis] = {"amount": ob.amount, "status": ob.status,
                                "allocated": Decimal(str(alloc))}

        issues = compare_order(order.status, expected, actual)
        if not issues:
            continue
        if repair and repairable(issues):
            try:
                sync_order_ledger(db, order.id)
                db.commit()
                fixed += 1
            except Exception:
                db.rollback()
                logger.exception("Ledger repair failed for order %s", order.id)
        report.append({"order_id": order.id, "issues": [
            {"basis": b, "code": c, "message": m} for b, c, m in issues]})
    return {"orders_checked": len(orders), "orders_with_issues": len(report),
            "orders_repaired": fixed, "issues": report}


def check_lot_stock(db: Session, repair: bool = False) -> dict:
    """
    Compare each lot's reserved_kg with the orders that still hold fish on it.
    Repair only lowers reserved_kg (fish that was delivered or cancelled but
    never taken off the books); a lot that holds LESS than its orders need is
    reported and left for a person.
    """
    from app.models.inventory_lot import LotStatus
    from app.services import order_rules
    from app.services.ledger_check import lot_reserved_drift

    orders = db.query(Order).filter(Order.lot_id != None).all()   # noqa: E711
    expected = order_rules.expected_reserved(orders)
    lots = db.query(InventoryLot).filter(
        (InventoryLot.reserved_kg > 0) | (InventoryLot.id.in_(list(expected) or [0]))).all()
    drift = lot_reserved_drift(lots, expected)

    out, fixed = [], 0
    by_id = {l.id: l for l in lots}
    for lot_id, have, want in drift:
        action = "report_only"
        if repair and have > want:
            lot = by_id[lot_id]
            lot.reserved_kg = want
            if lot.available_kg <= 0 and want <= 0:
                lot.lot_status = LotStatus.SOLD
                lot.is_active = False
            elif lot.lot_status in (LotStatus.RESERVED, LotStatus.PARTIALLY_SOLD) and lot.available_kg > 0:
                lot.lot_status = LotStatus.PARTIALLY_SOLD if want > 0 else LotStatus.AVAILABLE
            fixed += 1
            action = "reserved_lowered"
        out.append({"lot_id": lot_id, "reserved_kg": have,
                    "should_be_kg": want, "action": action})
    if fixed:
        db.commit()
    return {"lots_with_drift": len(out), "lots_repaired": fixed, "lots": out}
