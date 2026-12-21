# app/services/number_service.py
#
# Collision-safe sequence numbers for lot numbers and draft references.
#
# next_sequence() is ONE atomic SQL statement. On PostgreSQL a second
# transaction asking for the same key waits on the row lock until the
# first commits, then receives the next value — so duplicates cannot
# happen, even with several workers or simultaneous submissions.
# The increment is part of the caller's transaction, so a rolled-back
# save also rolls back its number (no gaps).

from sqlalchemy import text
from sqlalchemy.orm import Session


def next_sequence(db: Session, key: str) -> int:
    """Return the next integer (1, 2, 3 ...) for this counter key."""
    return db.execute(
        text(
            """
            INSERT INTO number_counters (counter_key, last_value)
            VALUES (:key, 1)
            ON CONFLICT (counter_key)
            DO UPDATE SET last_value = number_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"key": key},
    ).scalar_one()