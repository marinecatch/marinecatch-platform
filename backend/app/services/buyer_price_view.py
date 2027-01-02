"""
What a buyer sees as the price on the browse page.

Retail stays in selling_price_per_kg for every caller. An organization that
is approved for wholesale also gets its own wholesale price, with the
conditions that apply (a minimum quantity per line and a minimum basket),
so the dashboard does not show retail by default and hide the better price
until checkout. Anyone not approved never receives the wholesale price.
"""


def retail_fields(selling):
    return {"price_tier": "retail"}


def wholesale_fields(selling, wholesale, min_kg, min_basket_kes):
    """Extra browse fields for a wholesale-approved buyer on one lot."""
    wholesale = float(wholesale)
    selling = float(selling)
    return {
        "price_tier": "wholesale",
        "wholesale_price_per_kg": wholesale,
        "wholesale_min_kg": float(min_kg),
        "wholesale_min_basket_kes": float(min_basket_kes),
        "wholesale_saving_per_kg": round(max(selling - wholesale, 0.0), 2),
    }
