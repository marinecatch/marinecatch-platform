"""
Atomic counters for human-readable reference numbers.

One row per (prefix + date [+ site]) key, e.g. "LOT-20261221-KB".
Incremented with a single INSERT ... ON CONFLICT DO UPDATE, so two
requests can never be handed the same number.
"""
from sqlalchemy import Column, String, Integer
from app.database.connection import Base


class NumberCounter(Base):
    __tablename__ = "number_counters"

    counter_key = Column(String(60), primary_key=True)
    last_value  = Column(Integer, nullable=False, default=0)