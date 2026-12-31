"""
Deleting a mistaken or demo inventory lot.

Withdrawing a lot only hides it; the record stays in stock value and reports.
Deleting removes it for good, which is only safe when nothing real depends on
it. The rule is: a lot can be deleted only if no order, payment, payout,
advance, transport job or other business record points at it, and none of it
has been sold, reserved or reported spoiled.

Every table that has a foreign key to inventory_lots is found automatically
from the model metadata and put in one of three groups:

  DELETE_WITH_LOT  rows that belong to the lot alone (costs, price history,
                   temperature readings). Removed with it.
  UNLINK           records worth keeping on their own (photos, catch events,
                   custody and inspection history). Kept, with the lot link
                   cleared.
  anything else    blocks the deletion. A table added in the future is
                   therefore blocking until someone decides otherwise.

Stock-purchase obligations are handled on their own: one that is still open
with no money paid against it is cancelled with the lot; if any money was
paid, the lot cannot be deleted.

The rules (build_plan) are pure and unit-tested. The database part only reads
the references and carries the plan out in a single transaction.
"""
import json
import logging
from dataclasses import dataclass, field
from typing import List, Optional

log = logging.getLogger("lot_deletion")

DELETE_WITH_LOT = {"lot_costs", "pricing_audit", "lot_temperature_readings"}
UNLINK = {
    "custody_events", "quality_inspections", "catch_images",
    "catch_events", "catch_drafts",
}
SPECIAL = {"obligations"}

LABELS = {
    "orders": "orders",
    "supplier_payments": "supplier payments",
    "fisher_advances": "fisher advances",
    "transport_jobs": "transport jobs",
    "lpo_requests": "LPO requests",
    "traceability_chains": "traceability records",
    "compliance_documents": "compliance documents",
}

EPS = 1e-6


@dataclass
class Ref:
    table: str
    column: str
    nullable: bool
    count: int


@dataclass
class Plan:
    blockers: List[str] = field(default_factory=list)
    delete_rows: List[Ref] = field(default_factory=list)
    unlink_rows: List[Ref] = field(default_factory=list)
    cancel_obligations: bool = False
    unlink_obligations: bool = False

    @property
    def allowed(self) -> bool:
        return not self.blockers


class LotDeleteBlocked(Exception):
    def __init__(self, reasons):
        self.reasons = list(reasons)
        super().__init__("; ".join(self.reasons))


def build_plan(refs, weight_kg, available_kg, reserved_kg, obligations) -> Plan:
    """
    refs: list of Ref (every table with a foreign key to the lot, with the
    number of rows pointing at this lot).
    obligations: list of (status, basis, allocation_count) for this lot.
    """
    plan = Plan()

    if (reserved_kg or 0) > EPS:
        plan.blockers.append("part of this lot is reserved for an order")
    if (available_kg or 0) < (weight_kg or 0) - EPS:
        plan.blockers.append(
            "part of this lot has already been sold or reported spoiled; "
            "keep it as a record")

    for r in refs:
        if r.count <= 0 or r.table in SPECIAL:
            continue
        if r.table in DELETE_WITH_LOT:
            plan.delete_rows.append(r)
        elif r.table in UNLINK and r.nullable:
            plan.unlink_rows.append(r)
        else:
            what = LABELS.get(r.table, r.table.replace("_", " "))
            plan.blockers.append(f"it has {r.count} linked record(s) in {what}")

    for status, basis, allocations in obligations:
        if status == "cancelled":
            plan.unlink_obligations = True
        elif basis == "stock_purchase" and status == "open" and allocations == 0:
            plan.cancel_obligations = True
            plan.unlink_obligations = True
        elif allocations > 0:
            plan.blockers.append(
                "money has already been paid against the supplier purchase of this lot")
        else:
            plan.blockers.append(
                "it has a payment record that is not an unpaid stock purchase")
    return plan


# ── Database side ────────────────────────────────────────────────

def _fk_columns():
    """(table, column) pairs that point at inventory_lots.id."""
    from app.database.connection import Base
    out = []
    for table in Base.metadata.tables.values():
        if table.name == "inventory_lots":
            continue
        for col in table.columns:
            for fk in col.foreign_keys:
                if fk.column.table.name == "inventory_lots":
                    out.append((table, col))
    return out


def _lot_refs(db, lot_id):
    from sqlalchemy import select, func
    refs = []
    for table, col in _fk_columns():
        n = db.execute(
            select(func.count()).select_from(table).where(col == lot_id)
        ).scalar() or 0
        refs.append(Ref(table.name, col.name, bool(col.nullable), int(n)))
    return refs


def _lot_obligations(db, lot_id):
    from sqlalchemy import select, func
    from app.models.obligation import Obligation, Allocation
    rows = db.execute(
        select(Obligation.id, Obligation.status, Obligation.basis)
        .where(Obligation.lot_id == lot_id)
    ).all()
    out = []
    for oid, status, basis in rows:
        n = db.execute(
            select(func.count()).select_from(Allocation)
            .where(Allocation.obligation_id == oid)
        ).scalar() or 0
        out.append((status, basis, int(n)))
    return out


def plan_for(db, lot) -> Plan:
    return build_plan(
        _lot_refs(db, lot.id),
        lot.weight_kg, lot.available_kg, lot.reserved_kg,
        _lot_obligations(db, lot.id),
    )


def _snapshot(lot):
    def val(x):
        return getattr(x, "value", x)
    return {
        "id": lot.id, "lot_number": lot.lot_number, "species": lot.species,
        "weight_kg": lot.weight_kg, "available_kg": lot.available_kg,
        "lot_status": str(val(lot.lot_status)),
        "ownership": str(val(lot.ownership_type)),
        "source_user_id": lot.source_user_id,
        "selling_price_per_kg": str(lot.selling_price_per_kg),
        "purchase_price_per_kg": str(getattr(lot, "purchase_price_per_kg", None)),
    }


def delete_lot(db, lot_id: int, actor_id: Optional[int], reason: Optional[str] = None):
    """
    Delete one lot in a single transaction. Returns the snapshot of what was
    removed. Raises LotDeleteBlocked with the reasons if it may not be deleted.
    """
    from sqlalchemy import update, delete
    from sqlalchemy.exc import IntegrityError
    from app.models.inventory_lot import InventoryLot
    from app.models.obligation import Obligation

    lot = (db.query(InventoryLot).filter(InventoryLot.id == lot_id)
           .with_for_update().first())
    if lot is None:
        return None

    plan = plan_for(db, lot)
    if not plan.allowed:
        db.rollback()
        raise LotDeleteBlocked(plan.blockers)

    snap = _snapshot(lot)
    try:
        tables = {t.name: t for t, _ in _fk_columns()}
        for r in plan.delete_rows:
            t = tables[r.table]
            db.execute(delete(t).where(t.c[r.column] == lot_id))
        for r in plan.unlink_rows:
            t = tables[r.table]
            db.execute(update(t).where(t.c[r.column] == lot_id).values({r.column: None}))
        if plan.cancel_obligations:
            db.execute(update(Obligation)
                       .where(Obligation.lot_id == lot_id, Obligation.status == "open")
                       .values(status="cancelled"))
        if plan.unlink_obligations:
            db.execute(update(Obligation)
                       .where(Obligation.lot_id == lot_id)
                       .values(lot_id=None))
        db.expunge(lot)
        db.execute(delete(InventoryLot).where(InventoryLot.id == lot_id))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise LotDeleteBlocked(["another record still points at this lot"])
    except Exception:
        db.rollback()
        raise

    snap.update({"deleted_by": actor_id, "reason": reason})
    log.warning("LOT_DELETED %s", json.dumps(snap, default=str))
    return snap
