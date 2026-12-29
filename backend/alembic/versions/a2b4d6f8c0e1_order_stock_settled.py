"""orders.stock_settled_at: record when an order's stock hold ended

Revision ID: a2b4d6f8c0e1
Revises: f9a3c5e7b1d4
Create Date: 2026-12-29
"""
from alembic import op
import sqlalchemy as sa

revision = "a2b4d6f8c0e1"
down_revision = "f9a3c5e7b1d4"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("orders", sa.Column("stock_settled_at", sa.DateTime(timezone=True), nullable=True))
    # Orders that are already over have no hold left. Delivered orders were never
    # deducted before this change; the ledger check page shows the lots that drifted.
    op.execute(
        "UPDATE orders SET stock_settled_at = COALESCE(updated_at, created_at, now()) "
        "WHERE status IN ('cancelled', 'delivered', 'completed', 'refunded')"
    )


def downgrade():
    op.drop_column("orders", "stock_settled_at")
