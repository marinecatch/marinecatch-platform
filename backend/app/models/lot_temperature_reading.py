"""
Temperature log for an inventory lot (batch).

One row per reading. A lot can have many: at landing, in storage, in
transport, at delivery. Recorded manually today (admin / supplier);
a sensor or logger can write the same table later with source='sensor'.
"""
from sqlalchemy import (Column, Integer, Float, String, Text, DateTime,
                        ForeignKey, func)
from app.database.connection import Base


class LotTemperatureReading(Base):
    __tablename__ = "lot_temperature_readings"

    id                  = Column(Integer, primary_key=True, index=True)
    lot_id              = Column(Integer, ForeignKey("inventory_lots.id"),
                                 nullable=False, index=True)
    temperature_c       = Column(Float, nullable=False)
    stage               = Column(String(20), nullable=False, default="storage")
    location            = Column(String(150), nullable=True)
    recorded_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    recorded_by_name    = Column(String(100), nullable=True)
    source              = Column(String(20), nullable=False, default="manual")
    notes               = Column(Text, nullable=True)
    recorded_at         = Column(DateTime(timezone=True), nullable=False,
                                 server_default=func.now())
    created_at          = Column(DateTime(timezone=True), server_default=func.now())