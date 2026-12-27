"""whatsapp_messages: Meta message id and advert referral columns

Revision ID: a1b9c3d7e5f2
Revises: d9a4c6e1f3b7
Create Date: 2026-12-28
"""
from alembic import op
import sqlalchemy as sa

revision = "a1b9c3d7e5f2"
down_revision = "d9a4c6e1f3b7"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("whatsapp_messages", sa.Column("wa_message_id", sa.String(100), nullable=True))
    op.add_column("whatsapp_messages", sa.Column("ad_source_id", sa.String(100), nullable=True))
    op.add_column("whatsapp_messages", sa.Column("ad_source_type", sa.String(20), nullable=True))
    op.add_column("whatsapp_messages", sa.Column("ad_source_url", sa.String(500), nullable=True))
    op.add_column("whatsapp_messages", sa.Column("ad_headline", sa.String(300), nullable=True))
    op.add_column("whatsapp_messages", sa.Column("ctwa_clid", sa.String(300), nullable=True))
    op.create_unique_constraint("uq_whatsapp_messages_wa_message_id",
                                "whatsapp_messages", ["wa_message_id"])
    op.create_index("ix_whatsapp_messages_ad_source_id", "whatsapp_messages", ["ad_source_id"])


def downgrade():
    op.drop_index("ix_whatsapp_messages_ad_source_id", table_name="whatsapp_messages")
    op.drop_constraint("uq_whatsapp_messages_wa_message_id", "whatsapp_messages", type_="unique")
    for col in ("ctwa_clid", "ad_headline", "ad_source_url", "ad_source_type",
                "ad_source_id", "wa_message_id"):
        op.drop_column("whatsapp_messages", col)
