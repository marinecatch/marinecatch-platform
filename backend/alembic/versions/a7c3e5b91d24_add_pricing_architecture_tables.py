"""add pricing architecture tables and nullable pricing columns

Step 1 of the wholesale and retail pricing work. Structure and default
settings only: nothing reads these tables or columns yet, so prices,
quotes and orders behave exactly as before.

Revision ID: a7c3e5b91d24
Revises: c3d4e5f6a7b8
Create Date: 2026-12-22 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a7c3e5b91d24'
down_revision: Union[str, Sequence[str], None] = "c3d4e5f6a7b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── New tables ────────────────────────────────────────────
    op.create_table(
        "pricing_policy",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("price_tier", sa.String(20), nullable=False),
        sa.Column("target_margin", sa.Numeric(6, 4), nullable=True),
        sa.Column("floor_margin", sa.Numeric(6, 4), nullable=True),
        sa.Column("min_contribution_per_kg_kes", sa.Numeric(14, 2), nullable=True),
        sa.Column("seller_commission", sa.Numeric(6, 4), nullable=True),
        sa.Column("buyer_fee", sa.Numeric(6, 4), nullable=True),
        sa.Column("min_fee_per_order_kes", sa.Numeric(14, 2), nullable=True),
        sa.Column("min_basket_kes", sa.Numeric(14, 2), nullable=True),
        sa.Column("loss_allowance_pct", sa.Numeric(6, 4), nullable=True),
        sa.Column("storage_days_default", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("mode", "price_tier", name="uq_pricing_policy_mode_tier"),
        sa.CheckConstraint("mode IN ('traded', 'coordinated', 'logistics')",
                           name="ck_pricing_policy_mode"),
        sa.CheckConstraint("price_tier IN ('retail', 'wholesale')",
                           name="ck_pricing_policy_tier"),
    )

    op.create_table(
        "product_rules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("species", sa.String(50), nullable=False, server_default="*"),
        sa.Column("product_form", sa.String(30), nullable=False, server_default="*"),
        sa.Column("selling_unit", sa.String(20), nullable=False, server_default="kg"),
        sa.Column("min_wholesale_qty", sa.Numeric(10, 2), nullable=False),
        sa.Column("min_basket_override_kes", sa.Numeric(14, 2), nullable=True),
        sa.Column("loss_allowance_pct", sa.Numeric(6, 4), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("species", "product_form", name="uq_product_rules_species_form"),
        sa.CheckConstraint("min_wholesale_qty > 0", name="ck_product_rules_min_qty"),
    )

    op.create_table(
        "cost_lanes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("label", sa.String(120), nullable=False),
        sa.Column("standard_cost_per_kg", sa.Numeric(14, 2), nullable=False),
        sa.Column("basis_load_kg", sa.Numeric(10, 2), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("effective_from", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("standard_cost_per_kg >= 0", name="ck_cost_lanes_cost"),
    )

    op.create_table(
        "lot_costs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("lot_id", sa.Integer(), sa.ForeignKey("inventory_lots.id"), nullable=False),
        sa.Column("cost_type", sa.String(30), nullable=False),
        sa.Column("basis", sa.String(20), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("basis IN ('per_kg', 'per_shipment', 'per_order')",
                           name="ck_lot_costs_basis"),
        sa.CheckConstraint("amount >= 0", name="ck_lot_costs_amount"),
    )
    op.create_index("ix_lot_costs_lot_id", "lot_costs", ["lot_id"])

    op.create_table(
        "org_verifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("evidence_type", sa.String(40), nullable=False),
        sa.Column("evidence_ref", sa.String(200), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("submitted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('pending', 'accepted', 'rejected')",
                           name="ck_org_verifications_status"),
    )
    op.create_index("ix_org_verifications_organization_id", "org_verifications", ["organization_id"])

    op.create_table(
        "pricing_audit",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("lot_id", sa.Integer(), sa.ForeignKey("inventory_lots.id"), nullable=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=True),
        sa.Column("field", sa.String(40), nullable=False),
        sa.Column("old_value", sa.Numeric(14, 2), nullable=True),
        sa.Column("new_value", sa.Numeric(14, 2), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("second_approved_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("lot_id IS NOT NULL OR order_id IS NOT NULL",
                           name="ck_pricing_audit_target"),
    )
    op.create_index("ix_pricing_audit_lot_id", "pricing_audit", ["lot_id"])
    op.create_index("ix_pricing_audit_order_id", "pricing_audit", ["order_id"])

    op.create_table(
        "payment_fee_tariff",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("direction", sa.String(10), nullable=False),
        sa.Column("amount_from", sa.Numeric(14, 2), nullable=False),
        sa.Column("amount_to", sa.Numeric(14, 2), nullable=False),
        sa.Column("fee_kes", sa.Numeric(14, 2), nullable=True),
        sa.Column("fee_pct", sa.Numeric(6, 4), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("effective_from", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.CheckConstraint("direction IN ('receive', 'pay')", name="ck_payment_fee_tariff_direction"),
        sa.CheckConstraint("fee_kes IS NOT NULL OR fee_pct IS NOT NULL",
                           name="ck_payment_fee_tariff_fee"),
        sa.CheckConstraint("amount_to >= amount_from", name="ck_payment_fee_tariff_band"),
    )

    # ── New nullable columns on existing tables ───────────────
    op.add_column("inventory_lots", sa.Column("wholesale_price_per_kg", sa.Numeric(14, 2), nullable=True))
    op.add_column("inventory_lots", sa.Column("landed_cost_per_kg", sa.Numeric(14, 2), nullable=True))
    op.add_column("inventory_lots", sa.Column("price_set_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True))
    op.add_column("inventory_lots", sa.Column("price_set_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column("orders", sa.Column("price_tier", sa.String(20), nullable=True))
    op.add_column("orders", sa.Column("unit_cost_snapshot", sa.Numeric(14, 2), nullable=True))
    op.add_column("orders", sa.Column("buyer_fee_kes", sa.Numeric(14, 2), nullable=True))
    op.add_column("orders", sa.Column("fulfilment_kes", sa.Numeric(14, 2), nullable=True))

    op.add_column("organizations", sa.Column("wholesale_status", sa.String(20), nullable=False,
                                             server_default="none"))
    op.add_column("organizations", sa.Column("wholesale_approved_by", sa.Integer(),
                                             sa.ForeignKey("users.id"), nullable=True))
    op.add_column("organizations", sa.Column("wholesale_approved_at", sa.DateTime(timezone=True),
                                             nullable=True))
    op.add_column("organizations", sa.Column("credit_approved", sa.Boolean(), nullable=False,
                                             server_default=sa.text("false")))
    op.create_check_constraint(
        "ck_organizations_wholesale_status", "organizations",
        "wholesale_status IN ('none', 'applied', 'approved', 'suspended')")

    # ── Default settings (starting values, all editable later) ─
    policy = sa.table(
        "pricing_policy",
        sa.column("mode", sa.String), sa.column("price_tier", sa.String),
        sa.column("target_margin", sa.Numeric), sa.column("floor_margin", sa.Numeric),
        sa.column("min_contribution_per_kg_kes", sa.Numeric),
        sa.column("seller_commission", sa.Numeric), sa.column("buyer_fee", sa.Numeric),
        sa.column("min_basket_kes", sa.Numeric), sa.column("loss_allowance_pct", sa.Numeric),
        sa.column("storage_days_default", sa.Integer), sa.column("notes", sa.Text),
    )
    policy_rows = [
        {"mode": "traded", "price_tier": "wholesale",
         "target_margin": 0.20, "floor_margin": 0.10, "min_contribution_per_kg_kes": 100,
         "min_basket_kes": 12000, "loss_allowance_pct": 0.04, "storage_days_default": 3,
         "notes": "Owner approved 22 Dec 2026: floor 10% plus KES 100/kg; target 15-20% "
                  "(20-25% where the market allows); basket 12,000 to review after 30 orders. "
                  "Loss allowance and 3 storage days are ASSUMED."},
        {"mode": "traded", "price_tier": "retail",
         "target_margin": 0.30, "floor_margin": 0.10, "min_contribution_per_kg_kes": 100,
         "loss_allowance_pct": 0.04, "storage_days_default": 3,
         "notes": "Retail target margin of 30% is ASSUMED; to review against market prices."},
        {"mode": "coordinated", "price_tier": "wholesale",
         "seller_commission": 0.10, "buyer_fee": 0.03,
         "notes": "Owner approved 22 Dec 2026. Minimum fee per order still to be set."},
        {"mode": "coordinated", "price_tier": "retail",
         "seller_commission": 0.10, "buyer_fee": 0.04,
         "notes": "Owner approved 22 Dec 2026. Minimum fee per order still to be set."},
    ]
        # bulk_insert needs every row to carry the same columns
    for row in policy_rows:
        for column in ("target_margin", "floor_margin", "min_contribution_per_kg_kes",
                       "seller_commission", "buyer_fee", "min_basket_kes",
                       "loss_allowance_pct", "storage_days_default"):
            row.setdefault(column, None)
    op.bulk_insert(policy, policy_rows)

    rules = sa.table(
        "product_rules",
        sa.column("species", sa.String), sa.column("product_form", sa.String),
        sa.column("selling_unit", sa.String), sa.column("min_wholesale_qty", sa.Numeric),
        sa.column("notes", sa.Text),
    )
    op.bulk_insert(rules, [
        {"species": "*", "product_form": "*", "selling_unit": "kg", "min_wholesale_qty": 5,
         "notes": "Default 5 kg per product; species-specific rules to be added."},
    ])

    lanes = sa.table(
        "cost_lanes",
        sa.column("code", sa.String), sa.column("label", sa.String),
        sa.column("standard_cost_per_kg", sa.Numeric), sa.column("basis_load_kg", sa.Numeric),
        sa.column("notes", sa.Text),
    )
    op.bulk_insert(lanes, [
        {"code": "coast_to_nairobi",
         "label": "Coast to Nairobi via Kinondo and Ukunda, including cooler return",
         "standard_cost_per_kg": 63.75, "basis_load_kg": 40,
         "notes": "ASSUMED: mid of the owner's ranges on 22 Dec 2026 (KES 2,550 per 40 kg; "
                  "range 1,300-3,800). Replace with a measured figure."},
    ])


def downgrade() -> None:
    op.drop_constraint("ck_organizations_wholesale_status", "organizations", type_="check")
    op.drop_column("organizations", "credit_approved")
    op.drop_column("organizations", "wholesale_approved_at")
    op.drop_column("organizations", "wholesale_approved_by")
    op.drop_column("organizations", "wholesale_status")

    op.drop_column("orders", "fulfilment_kes")
    op.drop_column("orders", "buyer_fee_kes")
    op.drop_column("orders", "unit_cost_snapshot")
    op.drop_column("orders", "price_tier")

    op.drop_column("inventory_lots", "price_set_at")
    op.drop_column("inventory_lots", "price_set_by")
    op.drop_column("inventory_lots", "landed_cost_per_kg")
    op.drop_column("inventory_lots", "wholesale_price_per_kg")

    op.drop_table("payment_fee_tariff")
    op.drop_table("pricing_audit")
    op.drop_table("org_verifications")
    op.drop_table("lot_costs")
    op.drop_table("cost_lanes")
    op.drop_table("product_rules")
    op.drop_table("pricing_policy")
