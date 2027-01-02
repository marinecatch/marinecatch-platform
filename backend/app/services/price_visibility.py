"""
Who may see which market prices. Pure, no database.

The platform holds three kinds of price data, and they are not for everyone:

  listed   what buyers pay for lots that are on sale now
  payout   what MarineCatch pays fishers (average of real payouts)
  bmu      landing-price history from the BMU partner records

A buyer must not see what fishers are paid or the landing-price history, since
that shows the margin. A fisher, supplier or partner must not see what buyers
pay. Only admins see everything. An unknown role gets the buyer view, which is
the smallest.
"""

SELLER_ROLES = {"fisher", "supplier", "partner", "coordinator"}


def view_for(role) -> str:
    value = str(getattr(role, "value", role) or "").lower()
    if value == "admin":
        return "admin"
    if value in SELLER_ROLES:
        return "seller"
    return "buyer"


def shape(view: str, listed, payout, bmu) -> dict:
    """Return only what this view may see. Inputs are lists of plain dicts."""
    if view == "admin":
        return {
            "view": "admin",
            "platform_prices": listed,
            "payout_prices": payout,
            "bmu_intelligence": bmu,
        }
    if view == "seller":
        return {"view": "seller", "payout_prices": payout}
    return {"view": "buyer", "platform_prices": listed}
