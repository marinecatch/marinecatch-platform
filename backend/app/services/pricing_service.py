"""
Pricing service: one quote, used by /quote, /fees, place_order and LPO.

The arithmetic lives in pricing_rules.py. This file adds the database
reads (policy, buyer tier) and shapes the result for callers.

Switch: settings.PRICING_FEE_MODEL
  "legacy" keeps the two old fee engines; callers use is_new_model().
  "new"    routes everything through build_quote() below.
"""
from decimal import Decimal
from types import SimpleNamespace

from app.services import pricing_rules as rules

TRADED_OWNERSHIP = ("marinecatch_owned", "contract_reserved")

# Used only if a policy row is missing from the database
DEFAULT_COORDINATED = {
    "retail":    {"seller_commission": "0.10", "buyer_fee": "0.04",
                  "min_fee_per_order_kes": None},
    "wholesale": {"seller_commission": "0.10", "buyer_fee": "0.03",
                  "min_fee_per_order_kes": None},
}


def is_new_model():
    from app.config import settings
    return (settings.PRICING_FEE_MODEL or "legacy").strip().lower() == "new"


def _value(v):
    return getattr(v, "value", v)


def _f(x):
    """Decimal to float for the existing Float order columns."""
    return float(x) if x is not None else None


def mode_for(lot):
    return "traded" if _value(lot.ownership_type) in TRADED_OWNERSHIP else "coordinated"


# ── DATABASE READS ────────────────────────────────────────────────

def load_policy(db, mode, tier):
    """Policy row as a simple object; falls back to defaults if missing."""
    from app.models.pricing import PricingPolicy
    row = (db.query(PricingPolicy)
             .filter(PricingPolicy.mode == mode,
                     PricingPolicy.price_tier == tier).first())
    if row is not None:
        return row
    d = DEFAULT_COORDINATED.get(tier, DEFAULT_COORDINATED["retail"])
    return SimpleNamespace(**d)


def resolve_tier(db, buyer_id, lot):
    """
    Wholesale only when the buyer's organization is approved AND the lot
    has a wholesale price. Everyone else, including anonymous visitors,
    gets retail.
    """
    if not buyer_id or getattr(lot, "wholesale_price_per_kg", None) is None:
        return "retail"
    from app.models.user import User
    from app.models.organization import Organization
    org_id = db.query(User.organization_id).filter(User.id == buyer_id).scalar()
    if not org_id:
        return "retail"
    status = (db.query(Organization.wholesale_status)
                .filter(Organization.id == org_id).scalar())
    return "wholesale" if status == "approved" else "retail"


# ── THE QUOTE (no database) ───────────────────────────────────────

def build_quote_core(lot, quantity_kg, tier, policy, storage_days=1):
    """
    Pure: price and split one order line.

    Traded lots (MarineCatch owns the fish): the price is all-in, so the
    buyer pays the fish value only. Coordinated lots: the seller price is
    quoted gross; commission comes off the seller's payout, and the buyer
    pays price + fulfilment at cost + buyer fee.
    """
    qty = Decimal(str(quantity_kg))
    mode = mode_for(lot)

    if tier == "wholesale" and getattr(lot, "wholesale_price_per_kg", None) is not None:
        price = rules._d(lot.wholesale_price_per_kg)
    else:
        tier = "retail"
        price = rules._d(lot.selling_price_per_kg)
    fish_value = rules.money(price * qty)

    # Fulfilment pass-through: the lot's own storage, handling and QA fees
    storage = rules.money(
        qty * rules._d(getattr(lot, "cold_storage_fee_per_kg_per_day", 0))
        * Decimal(str(storage_days)))
    share = (qty / Decimal(str(lot.weight_kg))) if lot.weight_kg else Decimal("1")
    handling = rules.money(rules._d(getattr(lot, "handling_fee_kes", 0)) * share)
    qa = rules.money(rules._d(getattr(lot, "qa_fee_kes", 0)) * share)

    cost_per_kg = (getattr(lot, "landed_cost_per_kg", None)
                   or getattr(lot, "purchase_price_per_kg", None))

    if mode == "traded":
        commission = buyer_fee = fulfilment = rules.ZERO
        seller_payout = rules.ZERO
        total = fish_value
        revenue = fish_value
        margin = None
        if cost_per_kg:
            margin = fish_value - rules.money(rules._d(cost_per_kg) * qty)
        commission_rate = rules.ZERO
        buyer_rate = rules.ZERO
        fee_min_applied = False
    else:
        commission_rate = rules._d(policy.seller_commission)
        buyer_rate = rules._d(policy.buyer_fee)
        fulfilment = storage + handling + qa
        split = rules.coordinated_split(
            price, qty, commission_rate, buyer_rate,
            policy.min_fee_per_order_kes, fulfilment)
        commission, buyer_fee = split.seller_commission, split.buyer_fee
        seller_payout, total = split.seller_payout, split.buyer_total
        revenue = split.marinecatch_revenue
        margin = None
        fee_min_applied = buyer_fee > rules.money(fish_value * buyer_rate)

    total_fees = buyer_fee + fulfilment
    return {
        "pricing_model": "new",
        "pricing_mode": mode,
        "price_tier": tier,
        "quantity_kg": float(qty),
        "price_per_kg": _f(price),
        "fish_value_kes": _f(fish_value),
        "ownership_type": _value(lot.ownership_type),
        "unit_cost_per_kg": _f(rules._d(cost_per_kg)) if cost_per_kg else None,
        "fees": {
            "commission": {
                "commission_kes": _f(commission),
                "commission_rate": f"{commission_rate * 100:.1f}%",
                "commission_rate_pct": _f(commission_rate),
                "note": "Deducted from the seller's payout, not added to the buyer's total",
            },
            "buyer_fee": {
                "buyer_fee_kes": _f(buyer_fee),
                "buyer_fee_rate": f"{buyer_rate * 100:.1f}%",
                "minimum_applied": fee_min_applied,
            },
            "fulfilment": {
                "fulfilment_kes": _f(fulfilment),
                "storage_fee_kes": _f(storage),
                "handling_fee_kes": _f(handling),
                "qa_fee_kes": _f(qa),
            },
            # kept so existing screens that read these keys do not break
            "storage": {"storage_fee_kes": _f(storage)},
            "handling": {"handling_fee_kes": _f(handling)},
            "qa": {"qa_fee_kes": _f(qa)},
            "logistics": {"logistics_fee_kes": 0.0,
                          "note": "Last mile is quoted separately"},
            "total_fees_kes": _f(total_fees),
        },
        "totals": {
            "total_buyer_pays_kes": _f(total),
            "net_to_seller_kes": _f(seller_payout),
            "marinecatch_revenue_kes": _f(revenue),
            "marinecatch_margin_kes": _f(margin),
        },
        "total_buyer_pays_kes": _f(total),
        "storage_days": storage_days,
    }


def build_quote(db, lot, quantity_kg, buyer_id=None, storage_days=1):
    """Look up the buyer tier and policy, then quote."""
    tier = resolve_tier(db, buyer_id, lot)
    mode = mode_for(lot)
    policy = load_policy(db, mode, tier) if mode == "coordinated" else None
    return build_quote_core(lot, quantity_kg, tier, policy, storage_days)


def order_fields(quote):
    """
    The Order columns a quote fills in. platform_fee_kes is everything
    MarineCatch keeps as a fee (seller commission + buyer fee); the buyer
    total equals seller payout + platform fee + fulfilment, so the ledger
    and payment split stay consistent.
    """
    fees, totals = quote["fees"], quote["totals"]
    commission = fees["commission"]["commission_kes"] or 0.0
    buyer_fee = fees["buyer_fee"]["buyer_fee_kes"] or 0.0
    return {
        "price_per_kg": quote["price_per_kg"],
        "total_kes": totals["total_buyer_pays_kes"],
        "platform_fee_kes": round(commission + buyer_fee, 2),
        "net_to_fisher_kes": totals["net_to_seller_kes"],
        "commission_rate": fees["commission"]["commission_rate"],
        "price_tier": quote["price_tier"],
        "unit_cost_snapshot": quote["unit_cost_per_kg"],
        "buyer_fee_kes": buyer_fee,
        "fulfilment_kes": fees["fulfilment"]["fulfilment_kes"],
    }