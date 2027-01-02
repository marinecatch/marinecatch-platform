import pathlib
import unittest

from app.services import fisher_pricing as fp

INV = pathlib.Path(__file__).resolve().parents[1] / "app/api/v1/routes/inventory.py"


class PayoutMaths(unittest.TestCase):
    def test_payout_is_price_less_commission(self):
        self.assertEqual(fp.payout_per_kg(1000, "0.10"), 900.0)
        self.assertEqual(fp.payout_per_kg(1200, 0.10), 1080.0)

    def test_rounds_to_the_cent(self):
        self.assertEqual(fp.payout_per_kg(333, "0.10"), 299.7)
        self.assertEqual(fp.payout_per_kg(1001, "0.075"), 925.93)

    def test_no_commission_means_full_price(self):
        self.assertEqual(fp.payout_per_kg(1000, 0), 1000.0)

    def test_expected_payout_sums_kilos_times_payout(self):
        # the dashboard example: 50kg@1000, 20kg@1000, 85kg@1200, 10% commission
        total = (fp.expected_payout_kes(50, fp.payout_per_kg(1000, "0.10"))
                 + fp.expected_payout_kes(20, fp.payout_per_kg(1000, "0.10"))
                 + fp.expected_payout_kes(85, fp.payout_per_kg(1200, "0.10")))
        self.assertEqual(total, 154800.0)  # not the 172,000 gross

    def test_no_payout_for_stock_marinecatch_owns(self):
        self.assertEqual(fp.expected_payout_kes(50, None), 0.0)


class WhatTheFisherSees(unittest.TestCase):
    def test_before_inspection_asking_equals_price_and_is_unconfirmed(self):
        v = fp.lot_price_view(1000, 1000, False, "0.10")
        self.assertEqual(v["asking_price_per_kg"], 1000)
        self.assertEqual(v["payout_per_kg"], 900.0)
        self.assertFalse(v["price_confirmed"])
        self.assertFalse(v["price_adjusted"])

    def test_staff_price_is_flagged_as_adjusted_and_asking_is_kept(self):
        v = fp.lot_price_view(1200, 1000, True, "0.10")
        self.assertEqual(v["asking_price_per_kg"], 1000)
        self.assertEqual(v["payout_per_kg"], 1080.0)
        self.assertTrue(v["price_confirmed"])
        self.assertTrue(v["price_adjusted"])

    def test_confirmed_at_the_asking_price_is_not_adjusted(self):
        v = fp.lot_price_view(1000, 1000, True, "0.10")
        self.assertTrue(v["price_confirmed"])
        self.assertFalse(v["price_adjusted"])

    def test_unknown_original_is_not_invented_once_staff_set_the_price(self):
        v = fp.lot_price_view(1200, None, True, "0.10")
        self.assertIsNone(v["asking_price_per_kg"])
        self.assertFalse(v["price_adjusted"])

    def test_old_unpriced_lot_falls_back_to_the_current_price(self):
        v = fp.lot_price_view(1000, None, False, "0.10")
        self.assertEqual(v["asking_price_per_kg"], 1000)

    def test_owned_lots_show_no_payout(self):
        v = fp.lot_price_view(1000, 1000, False, "0.10", pays_commission=False)
        self.assertIsNone(v["payout_per_kg"])

    def test_view_has_no_buyer_price_key(self):
        self.assertNotIn("selling_price_per_kg", fp.lot_price_view(1000, 1000, False, "0.10"))


class RouteRules(unittest.TestCase):
    def setUp(self):
        self.src = INV.read_text()

    def test_fisher_list_no_longer_returns_the_buyer_price(self):
        i = self.src.index('@router.get("/my-lots/list")')
        j = self.src.index("# ── PROTECTED — calculate order value", i)
        block = self.src[i:j]
        self.assertNotIn('"selling_price_per_kg"', block)
        self.assertNotIn('"total_value_kes"', block)
        self.assertIn('"expected_payout_kes"', block)
        self.assertIn("**views[l.id]", block)

    def test_fisher_cannot_overwrite_a_price_staff_confirmed(self):
        self.assertIn("if not is_admin and lot.price_set_at is not None:", self.src)

    def test_staff_price_change_leaves_the_asking_price_alone(self):
        self.assertIn("lot.asking_price_per_kg = payload.selling_price_per_kg", self.src)
        self.assertIn("if is_admin:", self.src)


if __name__ == "__main__":
    unittest.main()
