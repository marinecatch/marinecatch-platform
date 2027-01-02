"""
What the public lot-detail endpoint may show.

Admins see everything. Everyone else, including anonymous visitors, sees only
lots that are public, and never the internal fields: the minimum price floor,
reserved stock, the IUU risk flag and MarineCatch's own fee settings.
"""

INTERNAL_FIELDS = (
    "min_price_per_kg",
    "reserved_kg",
    "iuu_risk_flag",
    "cold_storage_fee_per_kg_per_day",
    "handling_fee_kes",
    "qa_fee_kes",
    "logistics_responsibility",
    "batch_number",
)


def is_admin(role):
    return str(getattr(role, "value", role) or "").lower() == "admin"


def can_view(role, visibility):
    """Non-admins may open only public lots."""
    return is_admin(role) or (visibility or "public") == "public"


def shape(detail, role):
    """Remove internal fields for anyone who is not an admin."""
    if is_admin(role):
        return detail
    return {k: v for k, v in detail.items() if k not in INTERNAL_FIELDS}
