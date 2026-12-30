"""
Audit/rate-limit log for the public order-tracking endpoint
(GET /orders/track/{order_id}).

WHY THIS FILE EXISTS:
That endpoint has no login — anyone with an order ID and a phone number
can call it. Order IDs are small sequential integers, so without this
table there is nothing stopping a script from trying every order_id
against every phone number it can think of. One row is written per
attempt (success or failure); the route counts recent failures from
the same IP (and the same IP+order_id) before deciding whether to
even look the order up.
"""
from sqlalchemy import Column, Integer, String, Boolean, DateTime, func
from app.database.connection import Base


class TrackingAttempt(Base):
    __tablename__ = "tracking_attempts"

    id          = Column(Integer, primary_key=True, index=True)
    order_id    = Column(Integer, nullable=True, index=True)
    # nullable: an attempt against an order_id that doesn't exist at all
    # still gets logged and still counts against the IP's rate limit —
    # otherwise probing for valid IDs would be free.
    ip_address  = Column(String(64), nullable=True, index=True)
    success     = Column(Boolean, nullable=False, default=False)
    created_at  = Column(DateTime(timezone=True), server_default=func.now(),
                          index=True)
