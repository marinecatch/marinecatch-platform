"""
Work out credit and trust inputs for everyone with ledger entries.

  python -m scripts.refresh_scores           # preview, saves nothing
  python -m scripts.refresh_scores --apply   # save (sends no WhatsApp messages)
"""
import sys

import app.main  # noqa: F401  (loads every model)
from app.database.connection import SessionLocal
from app.models.compliance_profile import ComplianceProfile
from app.models.obligation import Obligation
from app.models.user import User
from app.services.score_service import (
    compute_buyer_stats, compute_supplier_stats, refresh_scores,
)


def main(apply: bool):
    db = SessionLocal()
    try:
        ids = sorted({row[0] for row in db.query(Obligation.counterparty_user_id).all()})
        print(f"Users with ledger entries: {len(ids)}")
        for user_id in ids:
            user = db.query(User).filter(User.id == user_id).first()
            name = user.name if user else f"user {user_id}"
            buyer = compute_buyer_stats(db, user_id)
            supplier = compute_supplier_stats(db, user_id)
            profile = db.query(ComplianceProfile).filter(
                ComplianceProfile.user_id == user_id).first()
            if buyer:
                print(f"{name}: buyer, now {user.credit_score} -> {buyer['score']}, "
                      f"on time {buyer['on_time_rate']}%, {buyer['orders']} invoices, "
                      f"owes KES {buyer['outstanding']:,.0f}")
            if supplier:
                note = "" if profile else "  (no compliance profile, trust score not updated)"
                print(f"{name}: supplier, {supplier['transactions']} paid sales, "
                      f"{supplier['volume_kg']:g} kg, KES {supplier['value_kes']:,.0f}{note}")

        if apply:
            refresh_scores(db, ids, notify=False)
            print("SAVED")
        else:
            print("PREVIEW ONLY, nothing saved")
    finally:
        db.close()


if __name__ == "__main__":
    main("--apply" in sys.argv)