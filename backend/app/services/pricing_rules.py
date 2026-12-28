"""
Pricing rules: pure arithmetic, no database, nothing imported from the app.

Two revenue modes (see the pricing design doc):

  Traded       MarineCatch owns the fish. Price is built from landed cost
               and a margin. Gross margin (profit / price) is used, never
               markup (profit / cost).
  Coordinated  The seller owns the fish. Seller price is quoted gross.
               The seller pays a commission, the buyer pays the seller
               price + fulfilment at cost + a buyer fee.

All money is returned as Decimal rounded to 2 places (KES). Inputs may be
int, float, str or Decimal. Percentages are fractions (0.20 = 20%).
"""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

ZERO = Decimal("0")
ONE = Decimal("1")
_CENT = Decimal("0.01")


def _d(value, default=ZERO):
    """Convert to Decimal; None becomes the default."""
    if value is None:
        return default
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def money(value):
    return _d(value).quantize(_CENT, rounding=ROUND_HALF_UP)


# ── COST BUILD-UP (traded mode) ───────────────────────────────────

def landed_cost_per_kg(purchase_per_kg, direct_costs_per_kg=0,
                       loss_pct=0, lane_cost_per_kg=0):
    """
    Cost of one saleable kg delivered to the buyer's lane.

    Direct costs (ice, storage, packaging) are added to the purchase price,
    then grossed up for loss: if 4% of what we buy is lost, every saleable
    kg has to carry the cost of the kg that was lost. The lane (transport)
    cost per kg is added after, because it is quoted per kg shipped.
    """
    loss = _d(loss_pct)
    if loss < 0 or loss >= 1:
        raise ValueError("loss_pct must be at least 0 and below 1")
    base = _d(purchase_per_kg) + _d(direct_costs_per_kg)
    return money(base / (ONE - loss) + _d(lane_cost_per_kg))


def cost_after_processing(cost_per_input_kg, input_kg, output_kg, processing_total):
    """
    Cost of one kg of processed product. The whole lot's cost (cost per kg
    times the kg that went in) plus the processing cost is spread over the
    kg that came out, so trim loss is carried by the product that is sold.
    """
    out = _d(output_kg)
    if out <= 0:
        raise ValueError("output_kg must be above 0")
    inp = _d(input_kg)
    if inp <= 0:
        raise ValueError("input_kg must be above 0")
    return money((_d(cost_per_input_kg) * inp + _d(processing_total)) / out)


def price_from_margin(landed_cost, target_margin):
    """Price that earns the target gross margin: cost / (1 - margin)."""
    margin = _d(target_margin)
    if margin < 0 or margin >= 1:
        raise ValueError("margin must be at least 0 and below 1")
    return money(_d(landed_cost) / (ONE - margin))


def floor_price(landed_cost, floor_margin, min_contribution_per_kg):
    """
    Lowest price we will accept. It is the HIGHER of
      - cost / (1 - floor margin), and
      - cost + the minimum contribution per kg.
    On cheap fish the per-kg minimum usually decides; on dear fish the
    margin does.
    """
    cost = _d(landed_cost)
    by_margin = price_from_margin(cost, floor_margin)
    by_contribution = money(cost + _d(min_contribution_per_kg))
    return max(by_margin, by_contribution)


def suggest_price(landed_cost, target_margin, floor_margin,
                  min_contribution_per_kg):
    """Target price, never below the floor."""
    target = price_from_margin(landed_cost, target_margin)
    floor = floor_price(landed_cost, floor_margin, min_contribution_per_kg)
    return max(target, floor)


def gross_margin(price, cost):
    """Profit as a share of price. None when price is zero."""
    price = _d(price)
    if price <= 0:
        return None
    return (price - _d(cost)) / price


def markup(price, cost):
    """Profit as a share of cost. Kept separate from margin on purpose."""
    cost = _d(cost)
    if cost <= 0:
        return None
    return (_d(price) - cost) / cost


@dataclass(frozen=True)
class FloorCheck:
    ok: bool
    floor: Decimal
    price: Decimal
    shortfall_per_kg: Decimal


def check_floor(price, landed_cost, floor_margin, min_contribution_per_kg):
    """Is this price at or above the floor? Used to warn, then to enforce."""
    floor = floor_price(landed_cost, floor_margin, min_contribution_per_kg)
    price = money(price)
    short = floor - price
    return FloorCheck(
        ok=price >= floor,
        floor=floor,
        price=price,
        shortfall_per_kg=short if short > 0 else ZERO,
    )


# ── ORDER RULES ───────────────────────────────────────────────────

def meets_min_quantity(quantity_kg, min_quantity_kg):
    """A wholesale line must reach the minimum kg. No minimum means yes."""
    if min_quantity_kg is None:
        return True
    return _d(quantity_kg) >= _d(min_quantity_kg)


@dataclass(frozen=True)
class BasketCheck:
    ok: bool
    total: Decimal
    minimum: Decimal
    shortfall: Decimal


def check_basket(basket_total_kes, min_basket_kes):
    """The whole basket (not one line) must reach the minimum value."""
    total = money(basket_total_kes)
    minimum = money(min_basket_kes)
    short = minimum - total
    return BasketCheck(
        ok=total >= minimum,
        total=total,
        minimum=minimum,
        shortfall=short if short > 0 else ZERO,
    )


# ── COORDINATED MODE (marketplace, consignment) ───────────────────

@dataclass(frozen=True)
class CoordinatedSplit:
    seller_gross: Decimal     # seller price x kg
    seller_commission: Decimal
    seller_payout: Decimal    # gross less commission
    buyer_fee: Decimal
    fulfilment: Decimal       # passed through at cost
    buyer_total: Decimal      # what the buyer pays
    marinecatch_revenue: Decimal  # commission + buyer fee (fulfilment is cost)


def coordinated_split(seller_price_per_kg, quantity_kg, seller_commission_rate,
                      buyer_fee_rate, min_buyer_fee_kes=None,
                      fulfilment_kes=0):
    """
    The seller price is quoted gross. Commission comes out of the seller's
    side only; it is never added to the buyer's total. The buyer pays the
    seller price, fulfilment at cost, and a buyer fee (at least the
    per-order minimum, when one is set).
    """
    gross = money(_d(seller_price_per_kg) * _d(quantity_kg))
    commission = money(gross * _d(seller_commission_rate))
    payout = gross - commission
    fee = money(gross * _d(buyer_fee_rate))
    if min_buyer_fee_kes is not None and gross > 0:
        fee = max(fee, money(min_buyer_fee_kes))
    fulfilment = money(fulfilment_kes)
    return CoordinatedSplit(
        seller_gross=gross,
        seller_commission=commission,
        seller_payout=payout,
        buyer_fee=fee,
        fulfilment=fulfilment,
        buyer_total=gross + fulfilment + fee,
        marinecatch_revenue=commission + fee,
    )


# ── TRADED MODE ORDER LINE ────────────────────────────────────────

@dataclass(frozen=True)
class TradedLine:
    line_total: Decimal
    cost_total: Decimal
    profit: Decimal
    margin: object  # Decimal or None


def traded_line(price_per_kg, landed_cost_per_kg_value, quantity_kg):
    """Revenue, cost and profit for one traded line."""
    qty = _d(quantity_kg)
    total = money(_d(price_per_kg) * qty)
    cost = money(_d(landed_cost_per_kg_value) * qty)
    return TradedLine(
        line_total=total,
        cost_total=cost,
        profit=total - cost,
        margin=gross_margin(total, cost),
    )


# ── PRODUCT RULES AND CART TIERS ──────────────────────────────────

def match_product_rule(rules_list, species, product_form):
    """
    Pick the most specific active rule: species + form, then species,
    then form, then the '*' / '*' default. Each rule needs .species,
    .product_form and .is_active. Returns None when nothing matches.
    """
    sp = (species or "").strip().lower()
    pf = (getattr(product_form, "value", product_form) or "").strip().lower()
    best, best_rank = None, -1
    for r in rules_list:
        if not r.is_active:
            continue
        rs, rf = (r.species or "*").lower(), (r.product_form or "*").lower()
        if rs not in ("*", sp) or rf not in ("*", pf):
            continue
        rank = (2 if rs == sp else 0) + (1 if rf == pf else 0)
        if rank > best_rank:
            best, best_rank = r, rank
    return best


@dataclass(frozen=True)
class CartTiers:
    tiers: tuple             # "wholesale" or "retail", one per line
    basket_total: Decimal    # whole basket at the best price each line can get
    min_basket: Decimal
    wholesale_applied: bool
    shortfall: Decimal       # how much more is needed for wholesale; 0 if none


def decide_cart_tiers(lines, min_basket_kes):
    """
    lines: dicts with candidate (bool), retail_value, wholesale_value.
    A candidate line is one the buyer could get wholesale on (approved
    buyer, wholesale price set, minimum kg met). They get it only if the
    WHOLE basket, with each line at its best price, reaches the minimum
    basket value. Otherwise every line is priced retail.
    """
    minimum = money(min_basket_kes)
    total = ZERO
    any_candidate = False
    for ln in lines:
        if ln["candidate"]:
            any_candidate = True
            total += money(ln["wholesale_value"])
        else:
            total += money(ln["retail_value"])
    if any_candidate and total >= minimum:
        tiers = tuple("wholesale" if ln["candidate"] else "retail" for ln in lines)
        return CartTiers(tiers, total, minimum, True, ZERO)
    short = minimum - total if any_candidate else ZERO
    return CartTiers(tuple("retail" for _ in lines), total, minimum, False,
                     short if short > 0 else ZERO)