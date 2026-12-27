"""add lot_temperature_readings

Revision ID: d9a4c6e1f3b7
Revises: e5f7a9c2b4d6
Create Date: 2026-12-26
"""
from alembic import op
import sqlalchemy as sa

revision = "d9a4c6e1f3b7"
down_revision = "e5f7a9c2b4d6"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "lot_temperature_readings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("lot_id", sa.Integer(), sa.ForeignKey("inventory_lots.id"), nullable=False),
        sa.Column("temperature_c", sa.Float(), nullable=False),
        sa.Column("stage", sa.String(20), nullable=False, server_default="storage"),
        sa.Column("location", sa.String(150), nullable=True),
        sa.Column("recorded_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("recorded_by_name", sa.String(100), nullable=True),
        sa.Column("source", sa.String(20), nullable=False, server_default="manual"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_lot_temperature_readings_id", "lot_temperature_readings", ["id"])
    op.create_index("ix_lot_temperature_readings_lot_id", "lot_temperature_readings", ["lot_id"])


def downgrade():
    op.drop_index("ix_lot_temperature_readings_lot_id", table_name="lot_temperature_readings")
    op.drop_index("ix_lot_temperature_readings_id", table_name="lot_temperature_readings")
    op.drop_table("lot_temperature_readings")