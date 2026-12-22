"""Add catch_images and species_catalog_images tables

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-22

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3d4e5f6a7b8'
down_revision: Union[str, Sequence[str], None] = 'b2c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # NOTE: enum values below are lowercase (matching the model's
    # values_callable=lambda x: [e.value for e in x]) — earlier migrations
    # in this repo baked in uppercase Python member names by mistake and
    # needed four separate follow-up "fix enum to lowercase" migrations.
    op.create_table(
        'catch_images',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('image_uuid', sa.String(length=36), nullable=False),
        sa.Column('draft_id', sa.Integer(), nullable=True),
        sa.Column('lot_id', sa.Integer(), nullable=True),
        sa.Column('inspection_id', sa.Integer(), nullable=True),
        sa.Column('kind', sa.Enum('catch', 'inspection', 'custody', name='imagekind'), nullable=False),
        sa.Column('storage_key_original', sa.String(length=500), nullable=False),
        sa.Column('storage_key_medium', sa.String(length=500), nullable=True),
        sa.Column('storage_key_thumb', sa.String(length=500), nullable=True),
        sa.Column('mime_type', sa.String(length=50), nullable=False),
        sa.Column('bytes', sa.BigInteger(), nullable=True),
        sa.Column('width', sa.Integer(), nullable=True),
        sa.Column('height', sa.Integer(), nullable=True),
        sa.Column('sha256', sa.String(length=64), nullable=True),
        sa.Column('exif_taken_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('exif_gps', sa.String(length=100), nullable=True),
        sa.Column('uploaded_by_user_id', sa.Integer(), nullable=True),
        sa.Column('channel', sa.Enum('web_fisher', 'web_admin', 'whatsapp', 'field_agent', name='imagechannel'), nullable=True),
        sa.Column('whatsapp_message_id', sa.String(length=100), nullable=True),
        sa.Column('is_primary', sa.Boolean(), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.Column('status', sa.Enum('active', 'removed', 'rejected', name='imagestatus'), nullable=False),
        sa.Column('verified_by_user_id', sa.Integer(), nullable=True),
        sa.Column('verified_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.ForeignKeyConstraint(['draft_id'], ['catch_drafts.id'], ),
        sa.ForeignKeyConstraint(['lot_id'], ['inventory_lots.id'], ),
        sa.ForeignKeyConstraint(['inspection_id'], ['quality_inspections.id'], ),
        sa.ForeignKeyConstraint(['uploaded_by_user_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['verified_by_user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('image_uuid'),
        sa.UniqueConstraint('whatsapp_message_id'),
    )
    op.create_index(op.f('ix_catch_images_id'), 'catch_images', ['id'], unique=False)
    op.create_index(op.f('ix_catch_images_image_uuid'), 'catch_images', ['image_uuid'], unique=True)
    op.create_index(op.f('ix_catch_images_draft_id'), 'catch_images', ['draft_id'], unique=False)
    op.create_index(op.f('ix_catch_images_lot_id'), 'catch_images', ['lot_id'], unique=False)
    op.create_index(op.f('ix_catch_images_inspection_id'), 'catch_images', ['inspection_id'], unique=False)
    op.create_index(op.f('ix_catch_images_sha256'), 'catch_images', ['sha256'], unique=False)
    op.create_index(op.f('ix_catch_images_status'), 'catch_images', ['status'], unique=False)

    op.create_table(
        'species_catalog_images',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('species_key', sa.String(length=50), nullable=False),
        sa.Column('species_id', sa.Integer(), nullable=True),
        sa.Column('storage_key', sa.String(length=500), nullable=False),
        sa.Column('alt_text', sa.String(length=200), nullable=True),
        sa.Column('credit', sa.String(length=200), nullable=True),
        sa.Column('license', sa.String(length=100), nullable=True),
        sa.Column('is_primary', sa.Boolean(), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.ForeignKeyConstraint(['species_id'], ['species.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_species_catalog_images_id'), 'species_catalog_images', ['id'], unique=False)
    op.create_index(op.f('ix_species_catalog_images_species_key'), 'species_catalog_images', ['species_key'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_species_catalog_images_species_key'), table_name='species_catalog_images')
    op.drop_index(op.f('ix_species_catalog_images_id'), table_name='species_catalog_images')
    op.drop_table('species_catalog_images')

    op.drop_index(op.f('ix_catch_images_status'), table_name='catch_images')
    op.drop_index(op.f('ix_catch_images_sha256'), table_name='catch_images')
    op.drop_index(op.f('ix_catch_images_inspection_id'), table_name='catch_images')
    op.drop_index(op.f('ix_catch_images_lot_id'), table_name='catch_images')
    op.drop_index(op.f('ix_catch_images_draft_id'), table_name='catch_images')
    op.drop_index(op.f('ix_catch_images_image_uuid'), table_name='catch_images')
    op.drop_index(op.f('ix_catch_images_id'), table_name='catch_images')
    op.drop_table('catch_images')

    sa.Enum(name='imagestatus').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='imagechannel').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='imagekind').drop(op.get_bind(), checkfirst=True)
