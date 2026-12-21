# app/api/v1/routes/settlement.py
#
# Settlement endpoints, backed by the unified ledger
# (obligations + allocations).
#
# Receivables come from orders and their payments. Supplier debts come
# from orders (supplier share) and from stock MarineCatch bought on
# credit. The older hand-entered receivable and supplier-payment
# endpoints are retired.

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.api.v1.routes.users import get_current_user
from app.services.settlement_service import get_working_capital_position
from app.services.ledger_service import allocated_total, pay_obligation
from app.services.settlement_rules import money, terms_label
from app.models.obligation import Obligation
from app.models.order import Order
from app.models.inventory_lot import InventoryLot
from app.models.user import User

router = APIRouter(prefix="/settlement", tags=["Settlement"])

OPEN = ("open", "partially_paid")

RETIRED = (
    "Retired. Receivables now come from orders and payments, and supplier "
    "purchases are recorded when the lot is created (purchase terms)."
)


def _admin(user):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")


def _aware(d):
    if d is not None and d.tzinfo is None:
        return d.replace(tzinfo=timezone.utc)
    return d


# ── LEDGER ROWS ───────────────────────────────────────────────────

def _describe(db: Session, o: Obligation) -> dict:
    """One ledger entry, with the names and stock details screens need."""
    who   = db.query(User).filter(User.id == o.counterparty_user_id).first()
    order = db.query(Order).filter(Order.id == o.order_id).first() if o.order_id else None
    lot   = db.query(InventoryLot).filter(InventoryLot.id == o.lot_id).first() if o.lot_id else None

    amount      = money(o.amount)
    paid        = allocated_total(db, o.id)
    outstanding = amount - paid

    now = datetime.now(timezone.utc)
    due = _aware(o.due_date)
    overdue = bool(due and due < now and o.status in OPEN)

    if o.basis == "sale" and order is not None:
        days = order.payment_terms_days or 0
    elif due and o.created_at:
        days = (due - _aware(o.created_at)).days
    else:
        days = None

    species = order.species if order else (lot.species if lot else None)
    qty     = order.quantity_kg if order else (lot.weight_kg if lot else None)
    name    = who.name if who else "—"
    phone   = who.phone if who else "—"

    return {
        "id":                  o.id,
        "reference":           o.reference,
        "invoice_number":      o.reference,
        "kind":                o.kind,
        "basis":               o.basis,
        "counterparty":        name,
        "buyer_name":          name,
        "supplier_name":       name,
        "buyer_phone":         phone,
        "supplier_phone":      phone,
        "buyer_id":            o.counterparty_user_id,
        "supplier_id":         o.counterparty_user_id,
        "order_id":            o.order_id,
        "lot_id":              o.lot_id,
        "amount_kes":          float(amount),
        "total_kes":           float(amount),
        "total_amount_kes":    float(amount),
        "purchase_amount_kes": float(amount),
        "paid_kes":            float(paid),
        "paid_amount_kes":     float(paid),
        "outstanding_kes":     float(outstanding),
        "payment_terms":       terms_label(days),
        "due_date":            o.due_date,
        "agreed_payment_date": o.due_date,
        "delivery_date":       o.created_at,
        "days_until_due":      (due - now).days if due else 0,
        "days_overdue":        (now - due).days if overdue else 0,
        "overdue":             overdue,
        "status":              "overdue" if overdue else o.status,
        "ledger_status":       o.status,
        "species":             species,
        "quantity_kg":         qty,
        "delivery_location":   order.delivery_address if order else None,
    }


def _rows(db: Session, kind: Optional[str] = None, status: Optional[str] = None,
          party_id: Optional[int] = None, only_open: bool = False) -> list:
    query = db.query(Obligation)
    if kind:
        query = query.filter(Obligation.kind == kind)
    if status and status != "overdue":
        query = query.filter(Obligation.status == status)
    else:
        query = query.filter(Obligation.status != "cancelled")
    if only_open or status == "overdue":
        query = query.filter(Obligation.status.in_(OPEN))
    if party_id:
        query = query.filter(Obligation.counterparty_user_id == party_id)

    rows = [_describe(db, o) for o in query.order_by(
        Obligation.due_date.asc().nullslast(), Obligation.id).all()]
    if status == "overdue":
        rows = [r for r in rows if r["overdue"]]
    return rows


# ── WORKING CAPITAL ───────────────────────────────────────────────

@router.get("/working-capital")
def working_capital(
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """MarineCatch working capital position — receivables vs payables."""
    _admin(current_user)
    return get_working_capital_position(db)


# ── LEDGER LISTS ──────────────────────────────────────────────────

@router.get("/obligations")
def list_obligations(
    kind:        Optional[str] = Query(None),    # receivable | payable
    status:      Optional[str] = Query(None),
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """Everything owed to or by MarineCatch, from the unified ledger."""
    _admin(current_user)
    rows = _rows(db, kind=kind, status=status)
    return {"total": len(rows), "obligations": rows}


@router.get("/receivables")
def list_receivables(
    status:      Optional[str] = Query(None),
    buyer_id:    Optional[int] = Query(None),
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """What buyers owe MarineCatch."""
    _admin(current_user)
    rows = _rows(db, kind="receivable", status=status, party_id=buyer_id)
    return {"total": len(rows), "receivables": rows}


@router.get("/receivables/overdue")
def overdue_receivables(
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """Receivables past their due date and still unpaid."""
    _admin(current_user)
    rows = _rows(db, kind="receivable", status="overdue")
    return {"total": len(rows), "overdue": rows}


@router.get("/supplier-payments")
def list_supplier_payments(
    status:      Optional[str] = Query(None),
    supplier_id: Optional[int] = Query(None),
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """What MarineCatch owes suppliers."""
    _admin(current_user)
    rows = _rows(db, kind="payable", status=status, party_id=supplier_id)
    return {"total": len(rows), "payments": rows}


@router.get("/supplier-payments/pending")
def pending_supplier_payments(
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """Supplier debts not yet fully paid."""
    _admin(current_user)
    rows = _rows(db, kind="payable", only_open=True)
    for r in rows:
        r["overdue"] = r["days_until_due"] < 0 and r["due_date"] is not None
    return {"total": len(rows), "pending": rows, "payments": rows}


# ── PAY A SUPPLIER FOR STOCK MARINECATCH BOUGHT ───────────────────

class ObligationPayment(BaseModel):
    amount:         float
    payment_method: str = "cash"   # cash, mpesa_manual, bank_transfer
    reference:      Optional[str] = None
    notes:          Optional[str] = None


@router.post("/obligations/{obligation_id}/pay")
def pay_stock_purchase(
    obligation_id: int,
    payload:       ObligationPayment,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """Record a payment to a supplier for stock MarineCatch bought."""
    _admin(current_user)

    try:
        ob, txn = pay_obligation(
            db=db, obligation_id=obligation_id, amount=payload.amount,
            method=payload.payment_method, reference=payload.reference,
            confirmed_by=current_user.name, notes=payload.notes,
        )
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    paid = allocated_total(db, ob.id)
    return {
        "success":               True,
        "reference":             ob.reference,
        "transaction_reference": txn.transaction_reference,
        "paid_kes":              float(paid),
        "outstanding_kes":       float(money(ob.amount) - paid),
        "status":                ob.status,
    }


# ── RETIRED: hand-entered receivables and supplier payments ───────

@router.post("/receivables", status_code=410)
def retired_create_receivable(current_user = Depends(get_current_user)):
    raise HTTPException(status_code=410, detail=RETIRED)


@router.post("/receivables/{receivable_id}/payment", status_code=410)
def retired_record_payment(receivable_id: int, current_user = Depends(get_current_user)):
    raise HTTPException(status_code=410, detail=RETIRED)


@router.post("/supplier-payments", status_code=410)
def retired_create_supplier_payment(current_user = Depends(get_current_user)):
    raise HTTPException(status_code=410, detail=RETIRED)


@router.post("/supplier-payments/{payment_id}/payout", status_code=410)
def retired_record_payout(payment_id: int, current_user = Depends(get_current_user)):
    raise HTTPException(status_code=410, detail=RETIRED)
