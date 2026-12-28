"""
One row per checkout (cart or single order) that may involve a payment.

Safaricom cannot take part in a database transaction, so a checkout moves
through recorded states and every failure or timeout has a way back:
the stock is held until expires_at and released automatically after that.
The allowed moves are in app/services/checkout_states.py and the set of
values is enforced here by a CHECK constraint.
"""
from sqlalchemy import (
    Column, Integer, String, Numeric, DateTime, Text, ForeignKey,
    CheckConstraint, UniqueConstraint, Index
)
from sqlalchemy.sql import func
from app.database.connection import Base

STATES = (
    "created", "reserved", "stk_initiated", "awaiting_payment",
    "paid", "failed", "expired", "reconciliation_required",
)


class CheckoutAttempt(Base):
    __tablename__ = "checkout_attempts"

    id = Column(Integer, primary_key=True)
    reference = Column(String(40), nullable=False, unique=True, index=True)
    buyer_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    status = Column(String(30), nullable=False, server_default="created", index=True)
    payment_timing = Column(String(20), nullable=False, server_default="pay_now")
    phone_number = Column(String(20), nullable=True)
    amount_kes = Column(Numeric(14, 2), nullable=False, server_default="0")
    stk_amount_kes = Column(Integer, nullable=True)      # what is sent to Safaricom (whole KES)
    cart_fingerprint = Column(String(64), nullable=False, index=True)
    idempotency_key = Column(String(100), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    checkout_request_id = Column(String(100), nullable=True, index=True)
    merchant_request_id = Column(String(100), nullable=True)
    failure_reason = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("buyer_id", "idempotency_key", name="uq_checkout_attempts_buyer_key"),
        CheckConstraint(
            "status IN (" + ", ".join(f"'{s}'" for s in STATES) + ")",
            name="ck_checkout_attempts_status"),
        Index("ix_checkout_attempts_open", "status", "expires_at"),
    )
