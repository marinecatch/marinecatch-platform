"""mpesa callbacks: one row per STK callback, unique receipt, quarantine for mismatches

Revision ID: f9a3c5e7b1d4
Revises: e8f2b4d6a1c3
Create Date: 2026-12-29
"""
from alembic import op
import sqlalchemy as sa

revision = "f9a3c5e7b1d4"
down_revision = "e8f2b4d6a1c3"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "mpesa_callbacks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("checkout_request_id", sa.String(100), nullable=True),
        sa.Column("merchant_request_id", sa.String(100), nullable=True),
        sa.Column("receipt", sa.String(40), nullable=True),
        sa.Column("amount_kes", sa.Numeric(14, 2), nullable=True),
        sa.Column("result_code", sa.Integer(), nullable=True),
        sa.Column("result_desc", sa.Text(), nullable=True),
        sa.Column("phone_masked", sa.String(20), nullable=True),
        sa.Column("outcome", sa.String(20), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("attempt_id", sa.Integer(), sa.ForeignKey("checkout_attempts.id"), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by", sa.String(100), nullable=True),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("receipt", name="uq_mpesa_callbacks_receipt"),
        sa.CheckConstraint("outcome IN ('applied', 'failed', 'quarantined')",
                           name="ck_mpesa_callbacks_outcome"),
    )
    op.create_index("ix_mpesa_callbacks_checkout_request_id", "mpesa_callbacks", ["checkout_request_id"])
    op.create_index("ix_mpesa_callbacks_attempt_id", "mpesa_callbacks", ["attempt_id"])
    op.create_index("ix_mpesa_callbacks_outcome", "mpesa_callbacks", ["outcome", "resolved_at"])


def downgrade():
    op.drop_table("mpesa_callbacks")
