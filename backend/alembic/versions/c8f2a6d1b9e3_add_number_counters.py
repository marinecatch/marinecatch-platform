"""add number_counters for collision-safe lot and draft numbers

Revision ID: c8f2a6d1b9e3
Revises: ed8ff562dafb
Create Date: 2026-12-21 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c8f2a6d1b9e3'
down_revision: Union[str, Sequence[str], None] = 'ed8ff562dafb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "number_counters",
        sa.Column("counter_key", sa.String(60), primary_key=True),
        sa.Column("last_value", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_table("number_counters")