"""set the minimum buyer fee per order to KES 60

The owner approved a minimum fee per order. KES 60 covers the two payment
charges (collection and payout) at the bottom of the KES 30-300 range.
Only fills rows that are still empty, so a later admin change is kept.

Revision ID: e5f7a9c2b4d6
Revises: a7c3e5b91d24
Create Date: 2026-12-25 10:00:00

"""
from typing import Sequence, Union

from alembic import op

revision: str = 'e5f7a9c2b4d6'
down_revision: Union[str, Sequence[str], None] = 'a7c3e5b91d24'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "UPDATE pricing_policy SET min_fee_per_order_kes = 60 "
        "WHERE mode = 'coordinated' AND min_fee_per_order_kes IS NULL"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE pricing_policy SET min_fee_per_order_kes = NULL "
        "WHERE mode = 'coordinated' AND min_fee_per_order_kes = 60"
    )