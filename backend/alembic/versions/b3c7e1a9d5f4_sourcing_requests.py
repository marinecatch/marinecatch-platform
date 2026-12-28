"""sourcing_requests table

Revision ID: b3c7e1a9d5f4
Revises: a1b9c3d7e5f2
Create Date: 2026-12-28
"""
from alembic import op
import sqlalchemy as sa

revision = "b3c7e1a9d5f4"
down_revision = "a1b9c3d7e5f2"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "sourcing_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(20), nullable=False, server_default="sourcing"),
        sa.Column("phone_number", sa.String(20), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("channel", sa.String(20), nullable=False, server_default="whatsapp"),
        sa.Column("species_key", sa.String(50), nullable=True),
        sa.Column("species_text", sa.String(100), nullable=True),
        sa.Column("product_form", sa.String(100), nullable=True),
        sa.Column("quantity_kg", sa.Numeric(10, 2), nullable=True),
        sa.Column("town", sa.String(100), nullable=True),
        sa.Column("needed_by_text", sa.String(100), nullable=True),
        sa.Column("customer_type", sa.String(30), nullable=True),
        sa.Column("raw_text", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="new"),
        sa.Column("lost_reason", sa.String(30), nullable=True),
        sa.Column("ad_source_id", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    for col in ("id", "kind", "phone_number", "species_key", "town",
                "status", "ad_source_id", "created_at"):
        op.create_index(f"ix_sourcing_requests_{col}", "sourcing_requests", [col])


def downgrade():
    for col in ("created_at", "ad_source_id", "status", "town",
                "species_key", "phone_number", "kind", "id"):
        op.drop_index(f"ix_sourcing_requests_{col}", table_name="sourcing_requests")
    op.drop_table("sourcing_requests")
