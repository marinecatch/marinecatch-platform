"""
Processing a lot into a new form (cubes, rings, peeled prawns ...).

When MarineCatch processes a lot it owns, the weight we can sell drops and
the cost of every sold kg rises, because the whole lot's cost plus the
processing cost is now carried by fewer kg. This module works that out and
updates the lot: stock becomes the processed weight, and the lot's landed
cost becomes the cost per processed kg, so the price floor, the suggested
prices and the order margin all see the true cost with no other change.

Marketplace lots (the fisher owns and prices the fish) keep the old behaviour:
the form and weight are recorded and nothing else changes.

Landing records are never touched: weight_kg and purchase_price_per_kg stay as
landed, so the supplier payment is unaffected.
"""
from decimal import Decimal

from app.services import pricing_rules as rules
from app.services import pricing_service


class ProcessingError(Exception):
    """Something the admin can fix; shown as a 400 or 409."""
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def match_default(rows, species, form):
    """Most specific active default: species + form, then '*' + form."""
    sp = (species or "").strip().lower()
    f = (getattr(form, "value", form) or "").strip().lower()
    best = None
    for r in rows:
        if not r.is_active or (r.product_form or "").lower() != f:
            continue
        rs = (r.species or "*").lower()
        if rs == sp:
            return r
        if rs == "*":
            best = r
    return best


def expected(default, input_kg):
    """(expected output kg, expected total processing cost) from a default."""
    if default is None:
        return None
    out = float(rules._d(default.yield_pct)) * float(input_kg)
    cost = float(rules._d(default.cost_per_input_kg_kes)) * float(input_kg)
    return round(out, 2), round(cost, 2)


def processed_cost_fields(base_cost_per_kg, input_kg, output_kg, processing_total):
    """Pure: the cost per processed kg and the yield actually achieved."""
    cost = rules.cost_after_processing(base_cost_per_kg, input_kg, output_kg, processing_total)
    return {
        "landed_cost_per_kg": cost,
        "yield_pct": round(float(output_kg) / float(input_kg), 4),
    }


def check_stock_untouched(lot):
    """Processing changes the stock weight, so nothing may be sold or held."""
    previous = lot.processed_weight_kg if lot.processed_at else lot.weight_kg
    reserved = float(lot.reserved_kg or 0)
    available = float(lot.available_kg)
    # a lot processed before this feature kept its landing weight as stock
    legacy = (lot.processed_at is not None and lot.pre_processing_cost_per_kg is None
              and abs(available - float(lot.weight_kg)) <= 0.01)
    if reserved > 0 or (abs(available - float(previous)) > 0.01 and not legacy):
        raise ProcessingError(
            "This lot already has stock sold or reserved, so its weight can no "
            "longer be changed. Record processing before the lot is sold.", 409)


def apply_processing(db, lot, form, processed_kg, processing_cost_kes, notes=None, now=None):
    """Database wrapper: reads the default and the lot's current cost, then
    updates the lot with apply_to_lot. The caller commits."""
    from app.models.pricing import ProcessingDefault
    form_value = getattr(form, "value", form)
    default = match_default(db.query(ProcessingDefault).all(), lot.species, form_value)

    def base_cost():
        policy = pricing_service._traded_policy(db)
        cost, _source = pricing_service.lot_cost(
            lot, policy, pricing_service._lane_cost(db),
            pricing_service._lot_per_kg_costs(db, lot))
        return cost

    return apply_to_lot(lot, form_value, processed_kg, processing_cost_kes, notes,
                        default, base_cost, pricing_service.mode_for(lot), now)


def apply_to_lot(lot, form_value, processed_kg, processing_cost_kes, notes,
                 default, base_cost, mode, now=None):
    """
    Pure apart from the lot it changes. processing_cost_kes is the total for
    the lot; None means "use the default rate for this species and form"
    (0 when there is none). base_cost() returns the lot's cost per kg before
    processing, or None when the lot has no cost.
    """
    from datetime import datetime, timezone

    processed_kg = float(processed_kg)
    input_kg = float(lot.weight_kg)
    if processed_kg <= 0:
        raise ProcessingError("Processed weight must be above 0")
    if processed_kg > input_kg:
        raise ProcessingError("Processed weight cannot be more than the landed weight")

    out = {"mode": mode, "warnings": []}
    traded = mode == "traded"

    if traded:
        check_stock_untouched(lot)

    if processing_cost_kes is None:
        processing_cost_kes = expected(default, input_kg)[1] if default else 0.0
        out["cost_source"] = "default" if default else "none"
    else:
        out["cost_source"] = "entered"
    processing_cost_kes = float(processing_cost_kes)

    lot.processed_form = form_value
    lot.processed_weight_kg = processed_kg
    lot.processing_notes = notes
    lot.processed_at = now or datetime.now(timezone.utc)
    out["yield_pct"] = round(processed_kg / input_kg, 4)

    if not traded:
        return out

    base = lot.pre_processing_cost_per_kg
    if base is None:
        base = base_cost()
    if base is None:
        out["warnings"].append(
            "This lot has no purchase price or landed cost, so the processed cost "
            "could not be worked out. Enter its cost, then record the processing again.")
    else:
        fields = processed_cost_fields(base, input_kg, processed_kg, processing_cost_kes)
        lot.pre_processing_cost_per_kg = rules.money(base)
        lot.landed_cost_per_kg = fields["landed_cost_per_kg"]
        out["cost_before_per_kg"] = float(rules.money(base))
        out["cost_after_per_kg"] = float(fields["landed_cost_per_kg"])

    lot.processing_cost_kes = rules.money(processing_cost_kes)
    lot.available_kg = processed_kg
    out["processing_cost_kes"] = float(rules.money(processing_cost_kes))
    return out
