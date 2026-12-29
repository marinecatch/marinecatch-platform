"""payout attempts: every supplier payout try is recorded, with an unknown state

Revision ID: b3d5f7a9c1e2
Revises: a2b4d6f8c0e1
Create Date: 2026-12-29
"""
from alembic import op
import sqlalchemy as sa

revision = "b3d5f7a9c1e2"
down_revision = "a2b4d6f8c0e1"
branch_labels = None
depends_on = None

STATES = ("pending", "submitted", "success", "failed", "unknown", "reconciliation_required")


def upgrade():
    op.create_table(
        "payout_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("internal_reference", sa.String(60), nullable=False),
        sa.Column("payment_transaction_id", sa.Integer(), sa.ForeignKey("payment_transactions.id"), nullable=False),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=True),
        sa.Column("amount_kes", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="pending"),
        sa.Column("conversation_id", sa.String(100), nullable=True),
        sa.Column("originator_conversation_id", sa.String(100), nullable=True),
        sa.Column("provider_receipt", sa.String(40), nullable=True),
        sa.Column("result_code", sa.Integer(), nullable=True),
        sa.Column("result_desc", sa.Text(), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(100), nullable=True),
        sa.Column("resolved_by", sa.String(100), nullable=True),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("internal_reference", name="uq_payout_attempts_reference"),
        sa.UniqueConstraint("provider_receipt", name="uq_payout_attempts_receipt"),
        sa.CheckConstraint("status IN (" + ", ".join(f"'{s}'" for s in STATES) + ")",
                           name="ck_payout_attempts_status"),
    )
    op.create_index("ix_payout_attempts_payment_transaction_id", "payout_attempts", ["payment_transaction_id"])
    op.create_index("ix_payout_attempts_order_id", "payout_attempts", ["order_id"])
    op.create_index("ix_payout_attempts_status", "payout_attempts", ["status"])
    op.create_index("ix_payout_attempts_conversation_id", "payout_attempts", ["conversation_id"])

    # Payouts started by the old code may or may not have reached the supplier
    # (a timeout was recorded as "failed"). Treat each as unknown so none is
    # sent a second time until someone has checked the M-Pesa statement.
    op.execute("""
        INSERT INTO payout_attempts
            (internal_reference, payment_transaction_id, order_id, amount_kes, status,
             conversation_id, failure_reason, created_by)
        SELECT 'MC-PO-' || COALESCE(order_id, 0) || '-L' || id, id, order_id,
               CAST(round(supplier_amount) AS integer), 'unknown',
               payout_reference,
               'Started before payout tracking existed. Check the M-Pesa statement, then resolve.',
               'migration'
        FROM payment_transactions
        WHERE payout_status::text IN ('processing', 'failed') AND supplier_amount > 0
    """)


def downgrade():
    op.drop_table("payout_attempts")
