"""add obligations and allocations

Revision ID: ed8ff562dafb
Revises: abf9168b953d
Create Date: 2026-12-16 15:57:17.565058

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ed8ff562dafb'
down_revision: Union[str, Sequence[str], None] = 'abf9168b953d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "obligations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reference", sa.String(50), nullable=False, unique=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("basis", sa.String(30), nullable=False),
        sa.Column("counterparty_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=True),
        sa.Column("lot_id", sa.Integer(), sa.ForeignKey("inventory_lots.id"), nullable=True),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("due_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("amount > 0", name="ck_obligations_amount"),
        sa.CheckConstraint(
            "(kind = 'receivable' AND basis = 'sale') OR "
            "(kind = 'payable' AND basis IN ('supplier_share', 'stock_purchase'))",
            name="ck_obligations_kind_basis"),
        sa.CheckConstraint(
            "status IN ('open', 'partially_paid', 'paid', 'cancelled')",
            name="ck_obligations_status"),
    )
    for column in ("counterparty_user_id", "order_id", "lot_id", "status"):
        op.create_index(f"ix_obligations_{column}", "obligations", [column])
    op.create_index(
        "uq_obligations_order_basis", "obligations", ["order_id", "basis"], unique=True,
        postgresql_where=sa.text("order_id IS NOT NULL AND status <> 'cancelled'"))
    op.create_index(
        "uq_obligations_lot_purchase", "obligations", ["lot_id"], unique=True,
        postgresql_where=sa.text("basis = 'stock_purchase' AND status <> 'cancelled'"))

    op.create_table(
        "allocations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("obligation_id", sa.Integer(), sa.ForeignKey("obligations.id"), nullable=False),
        sa.Column("payment_transaction_id", sa.Integer(),
                  sa.ForeignKey("payment_transactions.id"), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_allocations_amount"),
        sa.UniqueConstraint("obligation_id", "payment_transaction_id",
                            name="uq_allocations_obligation_payment"),
    )
    for column in ("obligation_id", "payment_transaction_id"):
        op.create_index(f"ix_allocations_{column}", "allocations", [column])


def downgrade() -> None:
    op.drop_table("allocations")
    op.drop_table("obligations")
