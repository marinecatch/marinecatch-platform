"""
Rate limiting / enumeration guard for the public order-tracking endpoint.

Two gates, both counting only FAILED attempts (a success never counts
against a legitimate customer who is just refreshing the page), both
sliding windows: once enough time passes that the offending failures
age out of the window, access resumes on its own — no separate unlock
step needed.

  - per (ip, order_id): max 5 failures in a 15-minute window. Stops
    someone grinding through phone numbers for one specific order.
  - per ip (any order_id): max 20 failures in a 15-minute window.
    Stops someone walking order_id=1,2,3,... to discover which ones
    exist, since each guess (right or wrong order) still costs a
    failure if the phone doesn't match.

Both thresholds are generous enough that a real customer who mistypes
their number a couple of times is never affected.
"""
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.tracking_attempt import TrackingAttempt

PER_ORDER_WINDOW_MIN   = 15
PER_ORDER_MAX_FAILURES = 5

PER_IP_WINDOW_MIN   = 15
PER_IP_MAX_FAILURES = 20


def _client_ip(request) -> str:
    # Behind a single EC2 instance today (no load balancer in front per
    # stored infra notes); fall back through common proxy headers first
    # in case that changes, then the raw peer address.
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip.strip()
    return request.client.host if request.client else "unknown"


def is_locked_out(db: Session, ip: str, order_id: int) -> bool:
    """True if either the per-order or per-IP failure budget is blown."""
    now = datetime.now(timezone.utc)

    per_order_since = now - timedelta(minutes=PER_ORDER_WINDOW_MIN)
    per_order_fails = (
        db.query(func.count(TrackingAttempt.id))
        .filter(
            TrackingAttempt.ip_address == ip,
            TrackingAttempt.order_id == order_id,
            TrackingAttempt.success.is_(False),
            TrackingAttempt.created_at >= per_order_since,
        )
        .scalar()
    )
    if per_order_fails >= PER_ORDER_MAX_FAILURES:
        return True

    per_ip_since = now - timedelta(minutes=PER_IP_WINDOW_MIN)
    per_ip_fails = (
        db.query(func.count(TrackingAttempt.id))
        .filter(
            TrackingAttempt.ip_address == ip,
            TrackingAttempt.success.is_(False),
            TrackingAttempt.created_at >= per_ip_since,
        )
        .scalar()
    )
    if per_ip_fails >= PER_IP_MAX_FAILURES:
        return True

    return False


def record_attempt(db: Session, ip: str, order_id: int, success: bool) -> None:
    db.add(TrackingAttempt(ip_address=ip, order_id=order_id, success=success))
    db.commit()
