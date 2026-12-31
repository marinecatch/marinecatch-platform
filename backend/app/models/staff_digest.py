"""One row per day for the overnight-requests digest, so it is sent once even with two server workers."""
from sqlalchemy import Column, Integer, String, Text, Date, DateTime
from datetime import datetime, timezone
from app.database.connection import Base


class StaffDigest(Base):
    __tablename__ = "staff_digests"

    id           = Column(Integer, primary_key=True)
    digest_date  = Column(Date, nullable=False, unique=True)     # the Nairobi morning it is for
    status       = Column(String(10), nullable=False, default="claimed")   # claimed, sent, failed
    attempts     = Column(Integer, nullable=False, default=0)
    request_count = Column(Integer, nullable=False, default=0)
    last_error   = Column(Text, nullable=True)
    created_at   = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at   = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc),
                          onupdate=lambda: datetime.now(timezone.utc))
