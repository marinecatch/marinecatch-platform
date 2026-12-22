"""
Read-only check of the pricing tables after the migration.

  python -m scripts.check_pricing_schema
"""
from sqlalchemy import text

import app.main  # noqa: F401  (loads every model)
from app.database.connection import SessionLocal

NEW_COLUMNS = {
    "inventory_lots": ["wholesale_price_per_kg", "landed_cost_per_kg", "price_set_by", "price_set_at"],
    "orders": ["price_tier", "unit_cost_snapshot", "buyer_fee_kes", "fulfilment_kes"],
    "organizations": ["wholesale_status", "wholesale_approved_by", "wholesale_approved_at", "credit_approved"],
}
TABLES = ["pricing_policy", "product_rules", "cost_lanes", "lot_costs",
          "org_verifications", "pricing_audit", "payment_fee_tariff"]


def main():
    db = SessionLocal()
    try:
        ok = True
        for table in TABLES:
            count = db.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
            print(f"{table}: {count} rows")
        for table, columns in NEW_COLUMNS.items():
            found = {r[0] for r in db.execute(text(
                "SELECT column_name FROM information_schema.columns WHERE table_name = :t"),
                {"t": table})}
            missing = [c for c in columns if c not in found]
            print(f"{table}: {'all new columns present' if not missing else 'MISSING ' + ', '.join(missing)}")
            ok = ok and not missing

        print("\nPricing policy:")
        for r in db.execute(text(
                "SELECT mode, price_tier, target_margin, floor_margin, min_contribution_per_kg_kes, "
                "seller_commission, buyer_fee, min_basket_kes FROM pricing_policy ORDER BY mode, price_tier")):
            print("  ", tuple(r))
        print("Product rules:", [tuple(r) for r in db.execute(text(
            "SELECT species, product_form, selling_unit, min_wholesale_qty FROM product_rules"))])
        print("Cost lanes:", [tuple(r) for r in db.execute(text(
            "SELECT code, standard_cost_per_kg, basis_load_kg FROM cost_lanes"))])

        print("\nRESULT:", "OK" if ok else "PROBLEM FOUND")
    finally:
        db.close()


if __name__ == "__main__":
    main()