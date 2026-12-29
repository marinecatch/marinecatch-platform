"""
Every M-Pesa STK callback we receive, and what we did with it.

The unique receipt number is what makes callbacks safe to repeat: Safaricom
can send the same callback twice, and a second row with the same receipt is
refused by the database. Callbacks that do not match what we expected
(unknown checkout, wrong amount, arrived after the hold expired) are stored
as 'quarantined' for an admin to resolve; they never confirm an order.
"""
from sqlalchemy import (
    Column, Integer, String, Numeric, DateTime, Text, ForeignKey, CheckConstraint
)
from sqlalchemy.sql import func
from app.database.connection import Base

OUTCOMES = ("applied", "failed", "quarantined")


class MpesaCallback(Base):
    __tablename__ = "mpesa_callbacks"

    id                  = Column(Integer, primary_key=True)
    checkout_request_id = Column(String(100), index=True)
    merchant_request_id = Column(String(100))
    receipt             = Column(String(40), unique=True)      # null for failed results
    amount_kes          = Column(Numeric(14, 2))
    result_code         = Column(Integer)
    result_desc         = Column(Text)
    phone_masked        = Column(String(20))
    outcome             = Column(String(20), nullable=False)
    reason              = Column(Text)
    attempt_id          = Column(Integer, ForeignKey("checkout_attempts.id"), index=True)
    resolved_at         = Column(DateTime(timezone=True))
    resolved_by         = Column(String(100))
    resolution_note     = Column(Text)
    created_at          = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        CheckConstraint("outcome IN ('applied', 'failed', 'quarantined')",
                        name="ck_mpesa_callbacks_outcome"),
    )
