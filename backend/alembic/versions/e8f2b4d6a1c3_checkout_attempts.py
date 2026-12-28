"""checkout attempts: a recorded state for every checkout that involves a payment

Revision ID: e8f2b4d6a1c3
Revises: d7e1a3c5b9f2
Create Date: 2026-12-29
"""
from alembic import op
import sqlalchemy as sa

revision = "e8f2b4d6a1c3"
down_revision = "d7e1a3c5b9f2"
branch_labels = None
depends_on = None

STATES = ("created", "reserved", "stk_initiated", "awaiting_payment",
          "paid", "failed", "expired", "reconciliation_required")


def upgrade():
    op.create_table(
        "checkout_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reference", sa.String(40), nullable=False),
        sa.Column("buyer_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="created"),
        sa.Column("payment_timing", sa.String(20), nullable=False, server_default="pay_now"),
        sa.Column("phone_number", sa.String(20), nullable=True),
        sa.Column("amount_kes", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("stk_amount_kes", sa.Integer(), nullable=True),
        sa.Column("cart_fingerprint", sa.String(64), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checkout_request_id", sa.String(100), nullable=True),
        sa.Column("merchant_request_id", sa.String(100), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("buyer_id", "idempotency_key", name="uq_checkout_attempts_buyer_key"),
        sa.CheckConstraint("status IN (" + ", ".join(f"'{s}'" for s in STATES) + ")",
                           name="ck_checkout_attempts_status"),
    )
    op.create_index("ix_checkout_attempts_reference", "checkout_attempts", ["reference"], unique=True)
    op.create_index("ix_checkout_attempts_buyer_id", "checkout_attempts", ["buyer_id"])
    op.create_index("ix_checkout_attempts_status", "checkout_attempts", ["status"])
    op.create_index("ix_checkout_attempts_cart_fingerprint", "checkout_attempts", ["cart_fingerprint"])
    op.create_index("ix_checkout_attempts_checkout_request_id", "checkout_attempts", ["checkout_request_id"])
    op.create_index("ix_checkout_attempts_open", "checkout_attempts", ["status", "expires_at"])
    op.add_column("orders", sa.Column("checkout_attempt_id", sa.Integer(),
                                      sa.ForeignKey("checkout_attempts.id"), nullable=True))
    op.create_index("ix_orders_checkout_attempt_id", "orders", ["checkout_attempt_id"])


def downgrade():
    op.drop_index("ix_orders_checkout_attempt_id", table_name="orders")
    op.drop_column("orders", "checkout_attempt_id")
    op.drop_table("checkout_attempts")
