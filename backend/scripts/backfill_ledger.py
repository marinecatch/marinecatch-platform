"""
Fill the ledger from existing orders.

  python -m scripts.backfill_ledger           # preview, saves nothing
  python -m scripts.backfill_ledger --apply   # save
"""
import sys

from sqlalchemy import func

import app.main  # noqa: F401  (loads every model)
from app.database.connection import SessionLocal
from app.models.obligation import Obligation
from app.models.order import Order
from app.services.ledger_service import sync_order_ledger


def main(apply: bool):
    db = SessionLocal()
    try:
        ids = [row[0] for row in db.query(Order.id).order_by(Order.id).all()]
        for order_id in ids:
            sync_order_ledger(db, order_id)

        print(f"Orders checked: {len(ids)}")
        for kind, status, count, total in db.query(
            Obligation.kind, Obligation.status,
            func.count(Obligation.id), func.sum(Obligation.amount),
        ).group_by(Obligation.kind, Obligation.status).all():
            print(f"{kind:11} {status:15} {count:5}  KES {total}")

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