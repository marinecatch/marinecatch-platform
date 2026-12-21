"""
Buyer credit scores and supplier trust inputs, worked out from the ledger.

Everything is recomputed from obligations and allocations each time, so
running it twice, or after a repeated callback, never double counts.
A scoring error is logged and never raised: it must not fail a payment.
"""
import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.compliance_profile import ComplianceProfile
from app.models.inventory_lot import InventoryLot
from app.models.obligation import Obligation, Allocation
from app.models.order import Order
from app.models.payment import PaymentTransaction
from app.models.user import User
from app.services.settlement_rules import (
    money, paid_on_time, is_overdue, credit_assessment, kra_prompt_due,
)

logger = logging.getLogger(__name__)
_pending_messages = set()


# ── WORKING IT OUT ────────────────────────────────────────────────

def compute_buyer_stats(db: Session, user_id: int):
    """Credit standing from the buyer's receivables; None if they have none."""
    rows = db.query(Obligation).filter(
        Obligation.kind == "receivable",
        Obligation.counterparty_user_id == user_id,
        Obligation.status != "cancelled",
    ).all()
    if not rows:
        return None

    ids = [o.id for o in rows]
    allocated = dict(db.query(
        Allocation.obligation_id, func.sum(Allocation.amount)
    ).filter(Allocation.obligation_id.in_(ids)).group_by(Allocation.obligation_id).all())
    last_paid = dict(db.query(
        Allocation.obligation_id, func.max(PaymentTransaction.paid_at)
    ).join(PaymentTransaction, PaymentTransaction.id == Allocation.payment_transaction_id
    ).filter(Allocation.obligation_id.in_(ids)).group_by(Allocation.obligation_id).all())

    today = datetime.now(timezone.utc).date()
    entries = []
    for o in rows:
        settled = o.status == "paid"
        entries.append({
            "settled":     settled,
            "on_time":     settled and paid_on_time(last_paid.get(o.id), o.due_date),
            "overdue":     is_overdue(o.due_date, today, o.status),
            "outstanding": money(o.amount) - money(allocated.get(o.id, 0)),
        })
    return credit_assessment(entries)


def compute_supplier_stats(db: Session, user_id: int):
    """Sales history from fully paid supplier debts; None if there are none at all."""
    rows = db.query(Obligation).filter(
        Obligation.kind == "payable",
        Obligation.counterparty_user_id == user_id,
        Obligation.status != "cancelled",
    ).all()
    if not rows:
        return None

    paid = [o for o in rows if o.status == "paid"]
    order_ids = [o.order_id for o in paid if o.order_id]
    lot_ids = [o.lot_id for o in paid if o.lot_id and not o.order_id]
    kg_by_order = dict(db.query(Order.id, Order.quantity_kg).filter(
        Order.id.in_(order_ids)).all()) if order_ids else {}
    kg_by_lot = dict(db.query(InventoryLot.id, InventoryLot.weight_kg).filter(
        InventoryLot.id.in_(lot_ids)).all()) if lot_ids else {}

    volume = sum((kg_by_order.get(o.order_id) if o.order_id
                  else kg_by_lot.get(o.lot_id)) or 0.0 for o in paid)
    return {
        "transactions": len(paid),
        "volume_kg":    float(volume),
        "value_kes":    float(sum(money(o.amount) for o in paid)),
    }


# ── SAVING IT ─────────────────────────────────────────────────────

def refresh_scores(db: Session, user_ids, notify: bool = True) -> None:
    """Recompute and save scores for these users."""
    from app.services.member_id_service import update_trust_score

    for user_id in {u for u in user_ids if u}:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            continue

        buyer = compute_buyer_stats(db, user_id)
        if buyer:
            user.credit_score            = buyer["score"]
            user.on_time_payment_rate    = buyer["on_time_rate"]
            user.total_orders_count      = buyer["orders"]
            user.outstanding_balance_kes = buyer["outstanding"]
            db.commit()

        supplier = compute_supplier_stats(db, user_id)
        profile = db.query(ComplianceProfile).filter(
            ComplianceProfile.user_id == user_id).first()
        if supplier and profile:
            before = profile.total_value_kes or 0.0
            profile.total_transactions = supplier["transactions"]
            profile.total_volume_kg    = supplier["volume_kg"]
            profile.total_value_kes    = supplier["value_kes"]
            db.commit()
            update_trust_score(db, user_id)

            if notify and user.phone and kra_prompt_due(
                    before, supplier["value_kes"], profile.kra_verified):
                _send_whatsapp(user.phone, _kra_message(user.name, supplier["value_kes"]))


def refresh_scores_safely(db: Session, user_ids, notify: bool = True) -> None:
    user_ids = list(user_ids)
    try:
        refresh_scores(db, user_ids, notify)
    except Exception:
        db.rollback()
        logger.exception("Score refresh failed for users %s", user_ids)


# ── KRA PROMPT ────────────────────────────────────────────────────

def _kra_message(name, total_kes):
    return (
        f"🎉 *Congratulations {name}!*\n\n"
        f"You've sold over KES {int(total_kes):,} through MarineCatch Africa.\n\n"
        f"💼 *Unlock Bigger Buyers*\n"
        f"Add your KRA PIN to qualify for hotels, processors, and export "
        f"buyers who need tax-compliant suppliers.\n\n"
        f"Reply with:\n*KRA A123456789B*\n"
        f"(replace with your actual KRA PIN)\n\nMarineCatch Africa 🐟"
    )


def _send_whatsapp(phone, text):
    """Best-effort send from synchronous code, inside or outside an event loop."""
    try:
        from app.services.whatsapp_service import send_text
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            asyncio.run(send_text(phone, text))
            return
        task = loop.create_task(send_text(phone, text))
        _pending_messages.add(task)
        task.add_done_callback(_pending_messages.discard)
    except Exception:
        logger.exception("KRA prompt not sent")