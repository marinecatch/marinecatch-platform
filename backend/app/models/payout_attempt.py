"""
One row per try at paying a supplier. A retry never overwrites an earlier
try, so the full history of an order's payout is kept. See
app/services/payout_rules.py for the states and what is allowed.
"""
from sqlalchemy import (
    Column, Integer, String, DateTime, Text, ForeignKey, CheckConstraint, UniqueConstraint
)
from sqlalchemy.sql import func
from app.database.connection import Base

STATES = ("pending", "submitted", "success", "failed", "unknown", "reconciliation_required")


class PayoutAttempt(Base):
    __tablename__ = "payout_attempts"

    id                         = Column(Integer, primary_key=True)
    internal_reference         = Column(String(60), nullable=False, unique=True)
    payment_transaction_id     = Column(Integer, ForeignKey("payment_transactions.id"),
                                        nullable=False, index=True)
    order_id                   = Column(Integer, ForeignKey("orders.id"), nullable=True, index=True)
    amount_kes                 = Column(Integer, nullable=False)       # what we asked Safaricom to send
    status                     = Column(String(30), nullable=False, default="pending", index=True)
    conversation_id            = Column(String(100), index=True)
    originator_conversation_id = Column(String(100))
    provider_receipt           = Column(String(40))
    result_code                = Column(Integer)
    result_desc                = Column(Text)
    failure_reason             = Column(Text)
    created_by                 = Column(String(100))
    resolved_by                = Column(String(100))
    resolution_note            = Column(Text)
    resolved_at                = Column(DateTime(timezone=True))
    created_at                 = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at                 = Column(DateTime(timezone=True), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("provider_receipt", name="uq_payout_attempts_receipt"),
        CheckConstraint("status IN (" + ", ".join(f"'{s}'" for s in STATES) + ")",
                        name="ck_payout_attempts_status"),
    )
