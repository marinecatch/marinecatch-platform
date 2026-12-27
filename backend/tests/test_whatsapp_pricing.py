import sys, types, unittest
from types import SimpleNamespace as NS

sys.path.insert(0, ".")
from app.services import whatsapp_pricing as wp
from app.services import pricing_service as ps


class PriceLine(unittest.TestCase):
    def setUp(self):
        self._orig = (ps.is_new_model, ps.resolve_tier, ps.min_wholesale_kg, ps.wholesale_min_basket)
        self.lot = NS(selling_price_per_kg=900, wholesale_price_per_kg=800)

    def tearDown(self):
        ps.is_new_model, ps.resolve_tier, ps.min_wholesale_kg, ps.wholesale_min_basket = self._orig

    def _on(self, tier):
        ps.is_new_model = lambda: True
        ps.resolve_tier = lambda db, b, lot: tier
        ps.min_wholesale_kg = lambda db, lot: 5
        ps.wholesale_min_basket = lambda db: 12000

    def test_legacy_shows_retail(self):
        ps.is_new_model = lambda: False
        self.assertEqual(wp.price_line(None, NS(id=1), self.lot), "KES 900/kg")

    def test_unknown_buyer_sees_retail_only(self):
        self._on("wholesale")
        self.assertEqual(wp.price_line(None, None, self.lot), "KES 900/kg")

    def test_retail_buyer_sees_retail(self):
        self._on("retail")
        self.assertEqual(wp.price_line(None, NS(id=1), self.lot), "KES 900/kg")

    def test_wholesale_buyer_sees_own_price_and_terms(self):
        self._on("wholesale")
        t = wp.price_line(None, NS(id=1), self.lot)
        self.assertIn("KES 800/kg wholesale", t)
        self.assertIn("from 5kg", t)
        self.assertIn("KES 12,000", t)


class Hints(unittest.TestCase):
    def test_no_hint_when_not_wholesale_buyer_or_applied(self):
        self.assertEqual(wp.wholesale_hint({}), "")
        self.assertEqual(wp.wholesale_hint({"quantity_kg": 6}), "")
        q = {"quantity_kg": 20, "wholesale": {"min_kg": 5, "min_basket_kes": 12000, "applied": True}}
        self.assertEqual(wp.wholesale_hint(q), "")

    def test_hint_for_small_quantity(self):
        q = {"quantity_kg": 3, "wholesale": {"min_kg": 5, "min_basket_kes": 12000, "applied": False}}
        self.assertIn("start at 5kg", wp.wholesale_hint(q))

    def test_hint_for_small_value(self):
        q = {"quantity_kg": 6, "wholesale": {"min_kg": 5, "min_basket_kes": 12000, "applied": False}}
        self.assertIn("KES 12,000", wp.wholesale_hint(q))


class Wording(unittest.TestCase):
    def test_confirmation_tags_wholesale_and_uses_order_values(self):
        o = NS(price_per_kg=800, price_tier="wholesale", total_kes=5200.4)
        t = wp.confirmation(o)
        self.assertIn("KES 800/kg (wholesale)", t)
        self.assertIn("KES 5,200", t)

    def test_confirmation_retail_with_hint(self):
        o = NS(price_per_kg=900, price_tier="retail", total_kes=5000)
        t = wp.confirmation(o, "Order more.")
        self.assertNotIn("wholesale)", t)
        self.assertIn("Order more.", t)

    def test_order_summary_has_fee_inclusive_total(self):
        t = wp.order_summary({"price_per_kg": 900, "total_buyer_pays_kes": 5460})
        self.assertIn("KES 5,460", t)


if __name__ == "__main__":
    unittest.main()
