"""more product forms (slices, cubes, rings, tentacles, tails, peeled prawns ...)

Revision ID: c5d9f1a3b7e2
Revises: b3c7e1a9d5f4
Create Date: 2026-12-28

Adds values to the existing Postgres enum `productform`. Existing rows are
untouched. Postgres cannot remove an enum value, so downgrade does nothing.
"""
from alembic import op

revision = "c5d9f1a3b7e2"
down_revision = "b3c7e1a9d5f4"
branch_labels = None
depends_on = None

NEW_FORMS = [
    "steaks", "loins", "slices", "cubes", "portions", "butterflied",
    "fillet_skinless", "rings", "tubes", "tentacles", "tails", "headless",
    "peeled_deveined", "peeled_deveined_tail_on", "meat", "claws",
    "half_shell", "roe", "salted", "minced",
]


def upgrade():
    # ADD VALUE must run outside a transaction block on older Postgres
    with op.get_context().autocommit_block():
        for value in NEW_FORMS:
            op.execute(f"ALTER TYPE productform ADD VALUE IF NOT EXISTS '{value}'")


def downgrade():
    pass
