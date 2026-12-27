"""
Price wording for the WhatsApp buyer flow.

The same rules as the website: a registered buyer whose organization is
approved for wholesale sees their own wholesale price (never anyone
else's), and every order goes through pricing_service so the total on
WhatsApp is the total on the website. Everyone else sees retail.

Nothing here changes prices. It only words them. In the legacy fee model
(PRICING_FEE_MODEL=legacy) every function returns the old plain wording.
"""


def _kes(n):
    return f"KES {float(n):,.0f}"


def price_line(db, buyer, lot):
    """
    One line for a stock list: the price per kg this buyer pays.
    Wholesale buyers see their wholesale price and the conditions.
    """
    from app.services import pricing_service
    retail = f"KES {lot.selling_price_per_kg}/kg"
    if not pricing_service.is_new_model() or buyer is None:
        return retail
    if pricing_service.resolve_tier(db, buyer.id, lot) != "wholesale":
        return retail
    min_kg = float(pricing_service.min_wholesale_kg(db, lot))
    min_basket = float(pricing_service.wholesale_min_basket(db))
    return (f"KES {lot.wholesale_price_per_kg}/kg wholesale "
            f"(from {min_kg:g}kg and {_kes(min_basket)} per order; "
            f"retail {retail})")


def wholesale_hint(quote):
    """
    A note for a wholesale buyer whose order did not reach wholesale pricing,
    saying what is missing. Empty when it does not apply.
    quote: the dict from pricing_service.build_quote.
    """
    w = (quote or {}).get("wholesale")
    if not w or w.get("applied"):
        return ""
    min_kg = float(w["min_kg"])
    min_basket = float(w["min_basket_kes"])
    qty = float(quote["quantity_kg"])
    if qty < min_kg:
        return (f"Wholesale prices start at {min_kg:g}kg. "
                f"Order {min_kg:g}kg or more to get yours.")
    return (f"Wholesale prices need an order of {_kes(min_basket)} or more. "
            f"Order a little more to get yours.")


def order_summary(quote):
    """
    Lines for the pre-order message to an unregistered visitor: price and the
    total with fees, so it matches what a registered buyer would be charged.
    """
    return (f"• Price: KES {quote['price_per_kg']}/kg\n"
            f"• Total (with fees): {_kes(quote['total_buyer_pays_kes'])}\n")


def confirmation(order, quote_hint=""):
    """Confirmation lines for a placed order, from the order itself."""
    tier = getattr(order, "price_tier", None)
    tag = " (wholesale)" if tier == "wholesale" else ""
    text = (f"• Price: KES {order.price_per_kg}/kg{tag}\n"
            f"• Total: {_kes(order.total_kes)}\n")
    if quote_hint:
        text += f"\n{quote_hint}\n"
    return text
