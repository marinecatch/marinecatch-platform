"""merge heads — tracking_attempts (this session) + payout_attempts (concurrent)

No-op merge. Two migration chains diverged off the same parent while both
Claude sessions were working at once: a9f3c6d2e81b (tracking_attempts,
for the public order-tracking rate limit) and b3d5f7a9c1e2
(payout_attempts, from the concurrent checkout/payment-integrity patches).

Revision ID: c1d3e5f7a9b2
Revises: a9f3c6d2e81b, b3d5f7a9c1e2
Create Date: 2026-12-30 09:00:00

"""
from typing import Sequence, Union

revision: str = 'c1d3e5f7a9b2'
down_revision: Union[str, Sequence[str], None] = ('a9f3c6d2e81b', 'b3d5f7a9c1e2')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
