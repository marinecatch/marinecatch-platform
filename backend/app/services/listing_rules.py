"""
Where a newly logged lot starts, by ownership type. Pure, no database.

Stock that a fisher, supplier or consignor lists must pass inspection before
buyers can see it, so it starts private and shows in the inspection queue.
Stock that MarineCatch bought, or reserved for a contract, was inspected at
purchase and goes on sale at once.
"""

INSPECTION_FIRST = ("marketplace", "consignment")


def initial_visibility(ownership_type) -> str:
    """'private' (goes to the inspection queue) or 'public' (on sale at once)."""
    value = getattr(ownership_type, "value", ownership_type)
    return "private" if value in INSPECTION_FIRST else "public"
