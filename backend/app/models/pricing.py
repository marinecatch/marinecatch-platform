"""
Pricing architecture tables (Step 1: structure and defaults only).

Nothing reads these yet. They hold the pricing policy, minimum quantities,
standard lane costs, per-lot costs, buyer verification evidence, price
override history and the payment-fee tariff.

Species and product_form use '*' to mean "every species / every form".
Species values are matched in lower case.
"""
from sqlalchemy import (
    Column, Integer, String, Numeric, Boolean, DateTime, Text, ForeignKey,
    CheckConstraint, UniqueConstraint
)
from sqlalchemy.sql import func
from app.database.connection import Base


class PricingPolicy(Base):
    """Margins, fees and basket rule for one revenue mode and price tier."""
    __tablename__ = "pricing_policy"

    id = Column(Integer, primary_key=True)
    mode = Column(String(20), nullable=False)          # traded | coordinated | logistics
    price_tier = Column(String(20), nullable=False)    # retail | wholesale
    target_margin = Column(Numeric(6, 4), nullable=True)
    floor_margin = Column(Numeric(6, 4), nullable=True)
    min_contribution_per_kg_kes = Column(Numeric(14, 2), nullable=True)
    seller_commission = Column(Numeric(6, 4), nullable=True)
    buyer_fee = Column(Numeric(6, 4), nullable=True)
    min_fee_per_order_kes = Column(Numeric(14, 2), nullable=True)
    min_basket_kes = Column(Numeric(14, 2), nullable=True)
    loss_allowance_pct = Column(Numeric(6, 4), nullable=True)
    storage_days_default = Column(Integer, nullable=True)
    notes = Column(Text, nullable=True)
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("mode", "price_tier", name="uq_pricing_policy_mode_tier"),
        CheckConstraint("mode IN ('traded', 'coordinated', 'logistics')",
                        name="ck_pricing_policy_mode"),
        CheckConstraint("price_tier IN ('retail', 'wholesale')",
                        name="ck_pricing_policy_tier"),
    )


class ProductRule(Base):
    """Minimum wholesale quantity and selling unit by species and product form."""
    __tablename__ = "product_rules"

    id = Column(Integer, primary_key=True)
    species = Column(String(50), nullable=False, server_default="*")
    product_form = Column(String(30), nullable=False, server_default="*")
    selling_unit = Column(String(20), nullable=False, server_default="kg")  # kg | piece | dozen | pack
    min_wholesale_qty = Column(Numeric(10, 2), nullable=False)
    min_basket_override_kes = Column(Numeric(14, 2), nullable=True)
    loss_allowance_pct = Column(Numeric(6, 4), nullable=True)
    is_active = Column(Boolean, nullable=False, server_default="true")
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("species", "product_form", name="uq_product_rules_species_form"),
        CheckConstraint("min_wholesale_qty > 0", name="ck_product_rules_min_qty"),
    )


class CostLane(Base):
    """Standard transport cost per kg for a route, used until real per-trip costs are tracked."""
    __tablename__ = "cost_lanes"

    id = Column(Integer, primary_key=True)
    code = Column(String(40), nullable=False, unique=True)
    label = Column(String(120), nullable=False)
    standard_cost_per_kg = Column(Numeric(14, 2), nullable=False)
    basis_load_kg = Column(Numeric(10, 2), nullable=True)
    is_active = Column(Boolean, nullable=False, server_default="true")
    effective_from = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        CheckConstraint("standard_cost_per_kg >= 0", name="ck_cost_lanes_cost"),
    )


class LotCost(Base):
    """One cost line attributed to an inventory lot."""
    __tablename__ = "lot_costs"

    id = Column(Integer, primary_key=True)
    lot_id = Column(Integer, ForeignKey("inventory_lots.id"), nullable=False, index=True)
    cost_type = Column(String(30), nullable=False)   # ice | packaging | storage | transport | handling | processing | other
    basis = Column(String(20), nullable=False)       # per_kg | per_shipment | per_order
    amount = Column(Numeric(14, 2), nullable=False)
    notes = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        CheckConstraint("basis IN ('per_kg', 'per_shipment', 'per_order')",
                        name="ck_lot_costs_basis"),
        CheckConstraint("amount >= 0", name="ck_lot_costs_amount"),
    )


class OrgVerification(Base):
    """One piece of evidence submitted for an organization's wholesale verification."""
    __tablename__ = "org_verifications"

    id = Column(Integer, primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    evidence_type = Column(String(40), nullable=False)
    # kra_pin | business_permit | company_registration | premises_photo |
    # business_till_payment | trade_reference | admin_call
    evidence_ref = Column(String(200), nullable=True)
    notes = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, server_default="pending")  # pending | accepted | rejected
    submitted_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint("status IN ('pending', 'accepted', 'rejected')",
                        name="ck_org_verifications_status"),
    )


class PricingAudit(Base):
    """History of manual price changes and overrides."""
    __tablename__ = "pricing_audit"

    id = Column(Integer, primary_key=True)
    lot_id = Column(Integer, ForeignKey("inventory_lots.id"), nullable=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=True, index=True)
    field = Column(String(40), nullable=False)
    old_value = Column(Numeric(14, 2), nullable=True)
    new_value = Column(Numeric(14, 2), nullable=True)
    reason = Column(Text, nullable=True)
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    second_approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        CheckConstraint("lot_id IS NOT NULL OR order_id IS NOT NULL",
                        name="ck_pricing_audit_target"),
    )


class PaymentFeeTariff(Base):
    """Payment charge bands MarineCatch pays. Empty until the payment flows are confirmed."""
    __tablename__ = "payment_fee_tariff"

    id = Column(Integer, primary_key=True)
    provider = Column(String(30), nullable=False)    # mpesa_till | mpesa_paybill | kcb_paybill | ...
    direction = Column(String(10), nullable=False)   # receive | pay
    amount_from = Column(Numeric(14, 2), nullable=False)
    amount_to = Column(Numeric(14, 2), nullable=False)
    fee_kes = Column(Numeric(14, 2), nullable=True)
    fee_pct = Column(Numeric(6, 4), nullable=True)
    is_active = Column(Boolean, nullable=False, server_default="true")
    effective_from = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    notes = Column(Text, nullable=True)

    __table_args__ = (
        CheckConstraint("direction IN ('receive', 'pay')", name="ck_payment_fee_tariff_direction"),
        CheckConstraint("fee_kes IS NOT NULL OR fee_pct IS NOT NULL",
                        name="ck_payment_fee_tariff_fee"),
        CheckConstraint("amount_to >= amount_from", name="ck_payment_fee_tariff_band"),
    )


class ProcessingDefault(Base):
    """
    Expected yield and processing cost for turning a lot into a form.

    yield_pct is the share of the input weight that is left after processing
    (0.50 = 3 kg of squid gives 1.5 kg of rings). cost_per_input_kg_kes is the
    labour and handling cost for each kg that goes in. These are starting
    estimates: they pre-fill "Record Processing" and are replaced by the real
    weighed output once a lot is processed. species '*' means every species.
    """
    __tablename__ = "processing_defaults"

    id = Column(Integer, primary_key=True)
    species = Column(String(50), nullable=False, server_default="*")
    product_form = Column(String(30), nullable=False)
    yield_pct = Column(Numeric(6, 4), nullable=False)
    cost_per_input_kg_kes = Column(Numeric(14, 2), nullable=False, server_default="0")
    is_active = Column(Boolean, nullable=False, server_default="true")
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("species", "product_form", name="uq_processing_defaults_species_form"),
        CheckConstraint("yield_pct > 0 AND yield_pct <= 1", name="ck_processing_defaults_yield"),
    )
