# app/models/sourcing_request.py
#
# WHY THIS FILE EXISTS:
# A buyer who asks for fish we do not list, or asks something a person must
# answer (delivery to an unquoted town, "I want a human"), is a demand signal.
# This table keeps each one as a structured record so the team can follow it
# up and, over time, see which species, towns and customer types are asked for.
#
# One row per person per species per day for sourcing requests (a repeat of
# the same request updates the row), so the counts are people, not messages.

from sqlalchemy import (Column, Integer, String, Text, DateTime, Numeric,
                        ForeignKey)
from datetime import datetime, timezone
from app.database.connection import Base


class SourcingRequest(Base):
    __tablename__ = "sourcing_requests"

    id           = Column(Integer, primary_key=True, index=True)

    kind         = Column(String(20), nullable=False, default="sourcing", index=True)
    # sourcing, delivery_query, human_request

    phone_number = Column(String(20), nullable=False, index=True)
    user_id      = Column(Integer, ForeignKey("users.id"), nullable=True)
    channel      = Column(String(20), nullable=False, default="whatsapp")

    species_key  = Column(String(50),  nullable=True, index=True)   # our canonical name
    species_text = Column(String(100), nullable=True)               # the words they used
    product_form = Column(String(100), nullable=True)
    quantity_kg  = Column(Numeric(10, 2), nullable=True)
    town         = Column(String(100), nullable=True, index=True)
    needed_by_text = Column(String(100), nullable=True)
    customer_type  = Column(String(30),  nullable=True)

    raw_text     = Column(Text, nullable=True)     # the first message
    notes        = Column(Text, nullable=True)     # later messages and team notes

    status       = Column(String(20), nullable=False, default="new", index=True)
    # new, in_progress, quoted, won, lost
    lost_reason  = Column(String(30), nullable=True)

    ad_source_id = Column(String(100), nullable=True, index=True)

    created_at   = Column(DateTime(timezone=True),
                          default=lambda: datetime.now(timezone.utc), index=True)
    updated_at   = Column(DateTime(timezone=True),
                          default=lambda: datetime.now(timezone.utc),
                          onupdate=lambda: datetime.now(timezone.utc))
