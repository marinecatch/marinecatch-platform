"""
Move unpaid hand-entered receivables and supplier payments into the ledger.

  python -m scripts.migrate_legacy_settlement           # preview, saves nothing
  python -m scripts.migrate_legacy_settlement --apply   # save

Only what is still unpaid moves, as one ledger entry for the unpaid amount.
Fully paid records stay in the old tables as history. Records whose order is
already in the ledger are left alone. The old tables are not changed, and
running this twice is safe.
"""
import sys
from decimal import Decimal

import app.main  # noqa: F401  (loads every model)
from app.database.connection import SessionLocal
from app.models.obligation import Obligation
from app.models.supplier_payment import SupplierPayment
from app.models.trade_receivable import TradeReceivable, ReceivableStatus
from app.services.settlement_rules import legacy_outstanding, money


def _exists(db, reference):
    return db.query(Obligation.id).filter(Obligation.reference == reference).first()


def _represented(db, order_id, basis):
    if not order_id:
        return False
    return db.query(Obligation.id).filter(
        Obligation.order_id == order_id, Obligation.basis == basis,
        Obligation.status != "cancelled").first() is not None


def main(apply: bool):
    db = SessionLocal()
    counts = {}
    amounts = {"receivable": Decimal("0"), "payable": Decimal("0")}
    history = {"receivable": Decimal("0"), "payable": Decimal("0")}

    def note(key):
        counts[key] = counts.get(key, 0) + 1

    try:
        for r in db.query(TradeReceivable).order_by(TradeReceivable.id).all():
            ref = f"MC-OB-LEGACY-R{r.id}"
            left = legacy_outstanding(r.total_amount_kes, r.paid_amount_kes)
            if r.status == ReceivableStatus.WRITTEN_OFF:
                note("receivable written off, left")
            elif _exists(db, ref):
                note("receivable already moved")
            elif left is None:
                history["receivable"] += money(r.total_amount_kes)
                note("receivable fully paid, left as history")
            elif _represented(db, r.order_id, "sale"):
                note("receivable already in ledger via its order")
            else:
                db.add(Obligation(
                    reference=ref, kind="receivable", basis="sale",
                    counterparty_user_id=r.buyer_id, order_id=r.order_id,
                    amount=left, due_date=r.due_date, status="open"))
                db.flush()
                amounts["receivable"] += left
                note("receivable moved")

        for p in db.query(SupplierPayment).order_by(SupplierPayment.id).all():
            ref = f"MC-OB-LEGACY-P{p.id}"
            left = legacy_outstanding(p.purchase_amount_kes, p.paid_amount_kes)
            if _exists(db, ref):
                note("payable already moved")
            elif left is None:
                history["payable"] += money(p.purchase_amount_kes)
                note("payable fully paid, left as history")
            elif _represented(db, p.order_id, "supplier_share"):
                note("payable already in ledger via its order")
            else:
                lot_free = p.lot_id and not db.query(Obligation.id).filter(
                    Obligation.lot_id == p.lot_id,
                    Obligation.basis == "stock_purchase",
                    Obligation.status != "cancelled").first()
                db.add(Obligation(
                    reference=ref, kind="payable", basis="stock_purchase",
                    counterparty_user_id=p.supplier_id,
                    lot_id=p.lot_id if lot_free else None,
                    amount=left, due_date=p.agreed_payment_date, status="open"))
                db.flush()
                amounts["payable"] += left
                note("payable moved")

        for key in sorted(counts):
            print(f"{counts[key]:4}  {key}")
        print(f"KES {amounts['receivable']}  unpaid receivables moved")
        print(f"KES {amounts['payable']}  unpaid supplier payments moved")
        print(f"KES {history['receivable']}  paid receivables left as history "
              "(no longer in Total Invoiced)")
        print(f"KES {history['payable']}  paid supplier payments left as history")

        if apply:
            db.commit()
            print("SAVED")
        else:
            db.rollback()
            print("PREVIEW ONLY, nothing saved")
    finally:
        db.close()


if __name__ == "__main__":
    main("--apply" in sys.argv)
