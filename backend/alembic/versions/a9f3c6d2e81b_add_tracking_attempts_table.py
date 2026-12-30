"""add tracking_attempts table for public order-tracking rate limiting

The public GET /orders/track/{order_id} endpoint has no login and is
keyed off a small sequential order_id plus a phone number. This table
logs every attempt (success or failure) so the route can throttle an
IP that is guessing phone numbers against one order, or walking
through order_ids looking for ones that exist.

Revision ID: a9f3c6d2e81b
Revises: d7e1a3c5b9f2
Create Date: 2026-12-29 09:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'a9f3c6d2e81b'
down_revision: Union[str, Sequence[str], None] = 'd7e1a3c5b9f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'tracking_attempts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('order_id', sa.Integer(), nullable=True),
        sa.Column('ip_address', sa.String(length=64), nullable=True),
        sa.Column('success', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_tracking_attempts_order_id', 'tracking_attempts', ['order_id'])
    op.create_index('ix_tracking_attempts_ip_address', 'tracking_attempts', ['ip_address'])
    op.create_index('ix_tracking_attempts_created_at', 'tracking_attempts', ['created_at'])


def downgrade() -> None:
    op.drop_index('ix_tracking_attempts_created_at', table_name='tracking_attempts')
    op.drop_index('ix_tracking_attempts_ip_address', table_name='tracking_attempts')
    op.drop_index('ix_tracking_attempts_order_id', table_name='tracking_attempts')
    op.drop_table('tracking_attempts')
