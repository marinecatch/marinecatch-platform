"""
What a fisher is shown about the price of their own lots. Pure, no database.

A lot has two prices that mean different things:
  asking   the fisher's own price, as entered when listing
  selling  the price buyers pay (the fisher's price until inspection, then the
           price MarineCatch confirms)

The fisher is paid the selling price less the seller commission, so that is
the figure worth showing: "you receive". The buyer side (fees, other buyers'
prices) is never part of what a fisher sees.
"""
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")


def _d(x):
    return Decimal(str(x if x is not None else 0))


def payout_per_kg(selling_price, commission_rate):
    """Selling price less the seller commission, rounded to the cent."""
    value = _d(selling_price) * (Decimal(1) - _d(commission_rate))
    return float(value.quantize(CENT, rounding=ROUND_HALF_UP))


def lot_price_view(selling, asking, confirmed, commission_rate, pays_commission=True):
    """Price fields for one lot in the fisher's own list."""
    payout = payout_per_kg(selling, commission_rate) if pays_commission else None
    return {
        "asking_price_per_kg": asking if asking is not None else (None if confirmed else selling),
        "payout_per_kg": payout,
        "price_confirmed": bool(confirmed),
        "price_adjusted": bool(confirmed and asking is not None
                               and float(asking) != float(selling)),
    }


def expected_payout_kes(available_kg, payout_per_kg_value):
    if payout_per_kg_value is None:
        return 0.0
    value = _d(available_kg) * _d(payout_per_kg_value)
    return float(value.quantize(CENT, rounding=ROUND_HALF_UP))
