"""
Pricing service: one quote, used by /quote, /fees, place_order and LPO.

The arithmetic lives in pricing_rules.py. This file adds the database
reads (policy, buyer tier) and shapes the result for callers.

Switch: settings.PRICING_FEE_MODEL
  "legacy" keeps the two old fee engines; callers use is_new_model().
  "new"    routes everything through build_quote() below.
"""
import logging
from decimal import Decimal
from types import SimpleNamespace

from app.services import pricing_rules as rules

logger = logging.getLogger(__name__)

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


# ── PRICE FLOOR ───────────────────────────────────────────────────
# Used when a price is set on a lot (create, edit, fisher price update).

DEFAULT_TRADED = {
    "floor_margin": "0.10",
    "min_contribution_per_kg_kes": "100",
    "loss_allowance_pct": "0.04",
    "storage_days_default": 3,
}


def enforcement_mode():
    from app.config import settings
    mode = (settings.PRICING_ENFORCEMENT or "warn").strip().lower()
    return mode if mode in ("off", "warn", "enforce") else "warn"


def evaluate_price(lot, price, policy, lane_cost_per_kg=0, extra_direct_per_kg=0):
    """
    Pure: is this per-kg price at or above the lot's floor?

    Two floors can apply, and the higher one wins:
      - Cost floor, for MarineCatch-owned lots with a known cost: the higher
        of cost/(1 - floor margin) and cost + minimum KES per kg.
        Cost is the lot's landed_cost_per_kg if set; otherwise estimated
        from the purchase price, the lot's storage fee for the default
        number of days, any per-kg lot costs, the loss allowance, and the
        standard lane cost. Ice and packaging are only counted if they are
        entered as lot costs, so an estimate can sit a little low.
      - The lot's own min_price_per_kg, if one was set.
    """
    price = rules.money(price)
    floors = []
    cost, source = None, None

    if mode_for(lot) == "traded":
        if getattr(lot, "landed_cost_per_kg", None):
            cost, source = rules._d(lot.landed_cost_per_kg), "set"
        elif getattr(lot, "purchase_price_per_kg", None):
            storage = (rules._d(getattr(lot, "cold_storage_fee_per_kg_per_day", 0))
                       * Decimal(str(policy.storage_days_default or 0)))
            cost = rules.landed_cost_per_kg(
                lot.purchase_price_per_kg,
                storage + rules._d(extra_direct_per_kg),
                policy.loss_allowance_pct, lane_cost_per_kg)
            source = "estimated"
        if cost is not None:
            floors.append(rules.floor_price(
                cost, policy.floor_margin, policy.min_contribution_per_kg_kes))

    if getattr(lot, "min_price_per_kg", None):
        floors.append(rules.money(lot.min_price_per_kg))

    if not floors:
        return {"applies": False, "ok": True}

    floor = max(floors)
    short = floor - price
    return {
        "applies": True,
        "ok": price >= floor,
        "floor_per_kg": _f(floor),
        "price_per_kg": _f(price),
        "shortfall_per_kg": _f(short) if short > 0 else 0.0,
        "cost_per_kg": _f(cost) if cost is not None else None,
        "cost_source": source,
    }


def _traded_policy(db):
    from app.models.pricing import PricingPolicy
    row = (db.query(PricingPolicy)
             .filter(PricingPolicy.mode == "traded",
                     PricingPolicy.price_tier == "retail").first())
    return row if row is not None else SimpleNamespace(**DEFAULT_TRADED)


def _lane_cost(db):
    from app.models.pricing import CostLane
    lane = (db.query(CostLane).filter(CostLane.is_active == True)
              .order_by(CostLane.effective_from.desc()).first())
    return lane.standard_cost_per_kg if lane is not None else 0


def _lot_per_kg_costs(db, lot):
    lot_id = getattr(lot, "id", None)
    if not lot_id:
        return 0
    from sqlalchemy import func
    from app.models.pricing import LotCost
    total = (db.query(func.coalesce(func.sum(LotCost.amount), 0))
               .filter(LotCost.lot_id == lot_id, LotCost.basis == "per_kg").scalar())
    return total or 0


def check_price(db, lot, price):
    """Floor check for one lot and price, reading policy and costs."""
    return evaluate_price(lot, price, _traded_policy(db),
                          _lane_cost(db), _lot_per_kg_costs(db, lot))


def _is_admin(user):
    return str(getattr(user, "role", "")).lower() in ("admin", "userrole.admin")


def enforce_price(db, lot, price, user=None, override_reason=None, old_price=None):
    """
    Check a price against the floor and act on PRICING_ENFORCEMENT.
    Returns the check result; result["price_warning"] is set when a price
    below the floor was allowed. Raises HTTP 400 in enforce mode unless an
    admin supplies an override_reason. Adds a pricing_audit row when the
    lot already exists; the caller commits.
    """
    from fastapi import HTTPException
    mode = enforcement_mode()
    if mode == "off":
        return {"applies": False, "ok": True}

    result = check_price(db, lot, price)
    if not result["applies"] or result["ok"]:
        return result

    msg = (f"Price KES {result['price_per_kg']:,.2f}/kg is below the floor of "
           f"KES {result['floor_per_kg']:,.2f}/kg "
           f"(short by KES {result['shortfall_per_kg']:,.2f}/kg)")
    reason = (override_reason or "").strip()

    if mode == "enforce":
        if not (_is_admin(user) and reason):
            raise HTTPException(
                status_code=400,
                detail=msg + ". An admin can override this by giving a reason.")
        result["overridden"] = True
        audit_reason = f"OVERRIDE below floor ({result['floor_per_kg']}): {reason}"
    else:
        result["price_warning"] = msg
        audit_reason = f"WARNING below floor ({result['floor_per_kg']}) — allowed in warn mode"
        logger.warning("%s [lot %s]", msg, getattr(lot, "lot_number", "new"))

    result["_audit"] = {"old": old_price, "new": price, "reason": audit_reason,
                        "user_id": getattr(user, "id", None)}
    if getattr(lot, "id", None):
        record_breach(db, lot, result)
    return result


def record_breach(db, lot, result):
    """Write the pricing_audit row for a below-floor price (caller commits)."""
    from app.models.pricing import PricingAudit
    a = result.pop("_audit", None)
    if not a or not getattr(lot, "id", None):
        return
    db.add(PricingAudit(
        lot_id=lot.id, field="selling_price_per_kg",
        old_value=a["old"], new_value=a["new"],
        reason=a["reason"], approved_by=a["user_id"]))