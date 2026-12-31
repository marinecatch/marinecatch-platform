"""staff_digests: send the overnight buyer-request digest once a day

Revision ID: c4e6a8b0d2f3
Revises: c1d3e5f7a9b2
Create Date: 2026-12-30
"""
from alembic import op
import sqlalchemy as sa

revision = "c4e6a8b0d2f3"
down_revision = "c1d3e5f7a9b2"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "staff_digests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("digest_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="claimed"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("request_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("digest_date", name="uq_staff_digests_date"),
    )


def downgrade():
    op.drop_table("staff_digests")
