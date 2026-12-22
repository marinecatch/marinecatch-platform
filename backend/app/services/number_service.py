# app/services/number_service.py
#
# Collision-safe sequence numbers for lot numbers, draft references,
# payments, invoices, shipments and other human-readable references.
#
# Both functions are ONE atomic SQL statement (INSERT ... ON CONFLICT DO
# UPDATE ... RETURNING). On PostgreSQL a second request for the same key
# waits on the row lock until the first one's transaction ends, then
# receives the next value — so duplicates cannot happen, even with several
# workers or simultaneous requests.
#
#   next_sequence()             runs in the CALLER's transaction. The number
#                               is released if the caller rolls back, but the
#                               counter row stays locked until the caller
#                               commits. Only use where commit follows at once.
#
#   next_sequence_autonomous()  runs in its OWN short transaction and commits
#                               immediately. No lock is ever held across the
#                               caller's slow work (e.g. an M-Pesa call). A
#                               failed save can leave a gap in the numbers —
#                               harmless for references. Use for payments.

from typing import Callable

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.connection import SessionLocal

_UPSERT = text(
    """
    INSERT INTO number_counters (counter_key, last_value)
    VALUES (:key, :start)
    ON CONFLICT (counter_key)
    DO UPDATE SET last_value = number_counters.last_value + 1
    RETURNING last_value
    """
)


def next_sequence(db: Session, key: str, start: int = 1) -> int:
    """Next integer for this counter key, inside the caller's transaction.
    `start` is only used the first time a key is seen."""
    return db.execute(_UPSERT, {"key": key, "start": start}).scalar_one()


def next_sequence_autonomous(key: str, start: int = 1) -> int:
    """Next integer for this counter key, committed immediately in its own
    transaction (the caller's open transaction is not touched)."""
    session = SessionLocal()
    try:
        value = session.execute(_UPSERT, {"key": key, "start": start}).scalar_one()
        session.commit()
        return value
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def allocate_number(
    key: str,
    template: str,
    is_taken: Callable[[str], bool],
    start: int = 1,
    attempts: int = 200,
) -> str:
    """Return a reference that is not already in use.

    template  e.g. "MC-PAY-20261221-{seq:05d}"
    is_taken  returns True if a candidate already exists in the table
              (covers rows created before the counter existed)
    start     first value for a brand-new counter key
    """
    for _ in range(attempts):
        seq = next_sequence_autonomous(key, start)
        candidate = template.format(seq=seq)
        if not is_taken(candidate):
            return candidate
    raise RuntimeError(f"Could not allocate a unique number for {key}")