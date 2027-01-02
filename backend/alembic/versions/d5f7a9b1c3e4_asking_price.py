"""inventory_lots.asking_price_per_kg: keep the seller's own price

Revision ID: d5f7a9b1c3e4
Revises: c4e6a8b0d2f3
Create Date: 2027-01-02

selling_price_per_kg is what buyers pay and can be confirmed or changed by
MarineCatch after inspection. asking_price_per_kg is the seller's own price and
is never overwritten by staff.

Existing lots: where MarineCatch has not set a price (price_set_at is empty),
the current price is still the seller's own, so it is copied. Where staff have
already set the price, the seller's original is not known and the column stays
empty; the fisher then sees only what they will receive.
"""
from alembic import op
import sqlalchemy as sa

revision = "d5f7a9b1c3e4"
down_revision = "c4e6a8b0d2f3"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("inventory_lots",
                  sa.Column("asking_price_per_kg", sa.Float(), nullable=True))
    op.execute(
        "UPDATE inventory_lots SET asking_price_per_kg = selling_price_per_kg "
        "WHERE price_set_at IS NULL")


def downgrade():
    op.drop_column("inventory_lots", "asking_price_per_kg")
