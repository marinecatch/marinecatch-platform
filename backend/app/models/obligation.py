"""
Unified settlement ledger.

Obligation = money owed (to MarineCatch, or by MarineCatch).
Allocation = how much of one money movement (PaymentTransaction) paid it.
"""
from sqlalchemy import (
    Column, Integer, String, Numeric, DateTime, ForeignKey,
    CheckConstraint, UniqueConstraint, Index, text
)
from sqlalchemy.sql import func
from app.database.connection import Base


class Obligation(Base):
    __tablename__ = "obligations"

    id = Column(Integer, primary_key=True)
    reference = Column(String(50), nullable=False, unique=True)
    kind = Column(String(20), nullable=False)    # receivable | payable
    basis = Column(String(30), nullable=False)   # sale | supplier_share | stock_purchase
    counterparty_user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=True, index=True)
    lot_id = Column(Integer, ForeignKey("inventory_lots.id"), nullable=True, index=True)
    amount = Column(Numeric(14, 2), nullable=False)
    due_date = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(20), nullable=False, server_default="open", index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_obligations_amount"),
        CheckConstraint(
            "(kind = 'receivable' AND basis = 'sale') OR "
            "(kind = 'payable' AND basis IN ('supplier_share', 'stock_purchase'))",
            name="ck_obligations_kind_basis"),
        CheckConstraint(
            "status IN ('open', 'partially_paid', 'paid', 'cancelled')",
            name="ck_obligations_status"),
        # The same debt can never be recorded twice
        Index("uq_obligations_order_basis", "order_id", "basis", unique=True,
              postgresql_where=text("order_id IS NOT NULL AND status <> 'cancelled'")),
        Index("uq_obligations_lot_purchase", "lot_id", unique=True,
              postgresql_where=text("basis = 'stock_purchase' AND status <> 'cancelled'")),
    )


class Allocation(Base):
    __tablename__ = "allocations"

    id = Column(Integer, primary_key=True)
    obligation_id = Column(Integer, ForeignKey("obligations.id"), nullable=False, index=True)
    payment_transaction_id = Column(
        Integer, ForeignKey("payment_transactions.id"), nullable=False, index=True)
    amount = Column(Numeric(14, 2), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_allocations_amount"),
        UniqueConstraint("obligation_id", "payment_transaction_id",
                         name="uq_allocations_obligation_payment"),
    )