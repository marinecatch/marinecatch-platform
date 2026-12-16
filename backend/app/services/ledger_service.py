"""
Keeps obligations and allocations in step with orders and payments.

sync_order_ledger is safe to run any number of times: it only adds
what is missing, so the same function serves live events and backfill.
"""
import logging

from sqlalchemy.orm import Session

from app.models.obligation import Obligation, Allocation
from app.models.order import Order
from app.models.inventory_lot import InventoryLot
from app.models.payment import PaymentTransaction, PaymentDirection
from app.services.settlement_rules import plan_order_ledger, obligation_status

logger = logging.getLogger(__name__)

PARTIES = {
    "sale":           ("receivable", "R", "buyer_id"),
    "supplier_share": ("payable",    "P", "fisherman_id"),
}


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