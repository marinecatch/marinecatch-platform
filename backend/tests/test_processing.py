import sys
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace as NS

sys.path.insert(0, ".")
# the pricing service imports sqlalchemy lazily inside functions only, so the
# pure parts below import cleanly without a database
from app.services import pricing_rules as rules
from app.services import processing_service as ps


def lot(weight=100.0, available=None, reserved=0.0, **kw):
    base = dict(weight_kg=weight, available_kg=weight if available is None else available,
                reserved_kg=reserved, processed_at=None, processed_weight_kg=None,
                processed_form=None, processing_notes=None, processing_cost_kes=None,
                pre_processing_cost_per_kg=None, landed_cost_per_kg=None, species="squid")
    base.update(kw)
    return NS(**base)


def row(species, form, y, c, active=True):
    return NS(species=species, product_form=form, yield_pct=Decimal(str(y)),
              cost_per_input_kg_kes=Decimal(str(c)), is_active=active)


class Rules(unittest.TestCase):
    def test_half_yield_doubles_the_fish_cost(self):
        # 3 kg of squid at KES 400 -> 1.5 kg of rings, 0 processing cost
        self.assertEqual(rules.cost_after_processing(400, 3, 1.5, 0), Decimal("800.00"))

    def test_processing_cost_is_spread_over_output(self):
        # 100 kg at 400, processing KES 6,000, 50 kg out -> (40,000 + 6,000) / 50
        self.assertEqual(rules.cost_after_processing(400, 100, 50, 6000), Decimal("920.00"))

    def test_zero_output_rejected(self):
        with self.assertRaises(ValueError):
            rules.cost_after_processing(400, 100, 0, 0)


class Defaults(unittest.TestCase):
    rows = [row("*", "slices", 0.62, 55), row("squid", "rings", 0.5, 60),
            row("*", "rings", 0.7, 10), row("*", "cubes", 0.58, 60, active=False)]

    def test_species_specific_wins(self):
        self.assertEqual(float(ps.match_default(self.rows, "squid", "rings").yield_pct), 0.5)

    def test_falls_back_to_all_species(self):
        self.assertEqual(float(ps.match_default(self.rows, "tuna", "slices").yield_pct), 0.62)
        self.assertEqual(float(ps.match_default(self.rows, "tuna", "rings").yield_pct), 0.7)

    def test_inactive_and_missing(self):
        self.assertIsNone(ps.match_default(self.rows, "tuna", "cubes"))
        self.assertIsNone(ps.match_default(self.rows, "tuna", "tails"))

    def test_expected(self):
        self.assertEqual(ps.expected(self.rows[0], 40), (24.8, 2200.0))
        self.assertIsNone(ps.expected(None, 40))


class Apply(unittest.TestCase):
    def go(self, l, kg, cost, default=None, base=400, mode="traded"):
        return ps.apply_to_lot(l, "rings", kg, cost, "n", default, lambda: base, mode,
                               now=datetime(2026, 1, 1, tzinfo=timezone.utc))

    def test_owned_lot_stock_and_cost_follow_the_yield(self):
        l = lot(100)
        out = self.go(l, 50, 6000)
        self.assertEqual(l.available_kg, 50.0)
        self.assertEqual(l.landed_cost_per_kg, Decimal("920.00"))
        self.assertEqual(l.pre_processing_cost_per_kg, Decimal("400.00"))
        self.assertEqual(l.weight_kg, 100)            # landing record untouched
        self.assertEqual(out["yield_pct"], 0.5)
        self.assertEqual(out["cost_after_per_kg"], 920.0)

    def test_default_rate_used_when_cost_blank(self):
        l = lot(100)
        out = self.go(l, 50, None, default=row("squid", "rings", 0.5, 60))
        self.assertEqual(out["cost_source"], "default")
        self.assertEqual(l.processing_cost_kes, Decimal("6000.00"))

    def test_recording_again_starts_from_the_same_base(self):
        l = lot(100)
        self.go(l, 50, 6000)
        self.go(l, 55, 6000)                          # corrected weight
        self.assertEqual(l.available_kg, 55.0)
        # (400*100 + 6000)/55
        self.assertEqual(l.landed_cost_per_kg, Decimal("836.36"))

    def test_marketplace_lot_is_only_recorded(self):
        l = lot(100)
        out = self.go(l, 50, 6000, mode="coordinated")
        self.assertEqual(l.available_kg, 100)
        self.assertIsNone(l.landed_cost_per_kg)
        self.assertEqual(l.processed_weight_kg, 50.0)
        self.assertNotIn("cost_after_per_kg", out)

    def test_sold_stock_blocks_the_change(self):
        with self.assertRaises(ps.ProcessingError) as c:
            self.go(lot(100, available=80), 50, 0)
        self.assertEqual(c.exception.status, 409)
        with self.assertRaises(ps.ProcessingError):
            self.go(lot(100, reserved=5), 50, 0)

    def test_more_than_landed_weight_rejected(self):
        with self.assertRaises(ps.ProcessingError):
            self.go(lot(100), 120, 0)

    def test_no_cost_gives_a_warning_but_still_updates_stock(self):
        l = lot(100)
        out = self.go(l, 50, 0, base=None)
        self.assertTrue(out["warnings"])
        self.assertEqual(l.available_kg, 50.0)
        self.assertIsNone(l.landed_cost_per_kg)

    def test_lot_processed_before_this_feature_can_be_recorded_again(self):
        old = lot(100, processed_at=datetime(2026, 1, 1), processed_weight_kg=90.0)
        self.go(old, 50, 0)
        self.assertEqual(old.available_kg, 50.0)


if __name__ == "__main__":
    unittest.main()
