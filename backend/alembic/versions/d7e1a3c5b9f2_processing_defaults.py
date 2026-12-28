"""processing defaults (yield and cost per species and form) and lot processing cost

Revision ID: d7e1a3c5b9f2
Revises: c5d9f1a3b7e2
Create Date: 2026-12-28

The starting numbers are estimates from the founder's description of how much
weight each cut loses, and placeholder labour costs. Edit them on the Pricing
Settings page; real weighed outputs replace them lot by lot.
"""
from alembic import op
import sqlalchemy as sa

revision = "d7e1a3c5b9f2"
down_revision = "c5d9f1a3b7e2"
branch_labels = None
depends_on = None

NOTE = "Starting estimate. Replace with measured figures."

# species, form, yield (share of input weight left), KES per input kg
SEED = [
    ("*", "whole_gutted", "0.85", "30"),
    ("*", "headed_gutted", "0.70", "40"),
    ("*", "fillet", "0.50", "70"),
    ("*", "fillet_skinless", "0.45", "80"),
    ("*", "steaks", "0.70", "45"),
    ("*", "loins", "0.45", "70"),
    ("*", "slices", "0.62", "55"),
    ("*", "cubes", "0.58", "60"),
    ("*", "portions", "0.55", "60"),
    ("*", "butterflied", "0.75", "50"),
    ("squid", "tubes", "0.50", "50"),
    ("squid", "rings", "0.50", "60"),
    ("squid", "tentacles", "0.25", "50"),
    ("octopus", "tentacles", "0.40", "60"),
    ("prawns", "headless", "0.65", "20"),
    ("prawns", "peeled_deveined", "0.50", "90"),
    ("prawns", "peeled_deveined_tail_on", "0.55", "100"),
    ("lobster", "tails", "0.50", "60"),
]


def upgrade():
    op.create_table(
        "processing_defaults",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("species", sa.String(50), nullable=False, server_default="*"),
        sa.Column("product_form", sa.String(30), nullable=False),
        sa.Column("yield_pct", sa.Numeric(6, 4), nullable=False),
        sa.Column("cost_per_input_kg_kes", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("species", "product_form", name="uq_processing_defaults_species_form"),
        sa.CheckConstraint("yield_pct > 0 AND yield_pct <= 1", name="ck_processing_defaults_yield"),
    )
    conn = op.get_bind()
    for species, form, y, cost in SEED:
        conn.execute(
            sa.text("INSERT INTO processing_defaults "
                    "(species, product_form, yield_pct, cost_per_input_kg_kes, notes) "
                    "VALUES (:s, :f, :y, :c, :n)"),
            {"s": species, "f": form, "y": y, "c": cost, "n": NOTE},
        )
    op.add_column("inventory_lots", sa.Column("processing_cost_kes", sa.Numeric(14, 2), nullable=True))
    op.add_column("inventory_lots", sa.Column("pre_processing_cost_per_kg", sa.Numeric(14, 2), nullable=True))


def downgrade():
    op.drop_column("inventory_lots", "pre_processing_cost_per_kg")
    op.drop_column("inventory_lots", "processing_cost_kes")
    op.drop_table("processing_defaults")
