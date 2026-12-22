import unittest
from decimal import Decimal

from app.services.pricing_rules import (
    landed_cost_per_kg, price_from_margin, floor_price, suggest_price,
    check_floor, gross_margin, markup, meets_min_quantity, check_basket,
    coordinated_split, traded_line,
)

D = Decimal


class CostBuildUp(unittest.TestCase):
    def test_squid_landed_cost_matches_design_doc(self):
        # purchase 700, ice 15 + storage 20 + packaging 2, 4% loss, lane 63.75
        self.assertEqual(landed_cost_per_kg(700, 37, 0.04, 63.75), D("831.46"))

    def test_cheaper_squid_landed_cost(self):
        self.assertEqual(landed_cost_per_kg(450, 37, 0.04, 63.75), D("571.04"))

    def test_loss_is_grossed_up_not_added(self):
        # 100 bought, 4% lost: each saleable kg costs 100 / 0.96
        self.assertEqual(landed_cost_per_kg(100, 0, 0.04, 0), D("104.17"))

    def test_loss_of_100_percent_is_rejected(self):
        with self.assertRaises(ValueError):
            landed_cost_per_kg(100, 0, 1, 0)

    def test_no_loss_no_lane(self):
        self.assertEqual(landed_cost_per_kg(500, 20), D("520.00"))


class PriceAndFloor(unittest.TestCase):
    def test_price_at_20_percent_margin(self):
        self.assertEqual(price_from_margin(D("831.46"), 0.20), D("1039.33"))

    def test_margin_is_not_markup(self):
        price = price_from_margin(100, 0.20)
        self.assertEqual(price, D("125.00"))
        self.assertEqual(gross_margin(price, 100), D("0.2"))
        self.assertEqual(markup(price, 100), D("0.25"))

    def test_margin_of_100_percent_is_rejected(self):
        with self.assertRaises(ValueError):
            price_from_margin(100, 1)

    def test_floor_uses_minimum_contribution_on_cheap_fish(self):
        # 10% margin gives 634.49, but cost + 100 is higher
        self.assertEqual(floor_price(D("571.04"), 0.10, 100), D("671.04"))

    def test_floor_uses_margin_on_dear_fish(self):
        # 10% margin gives 1111.11; cost + 100 is only 1100
        self.assertEqual(floor_price(1000, 0.10, 100), D("1111.11"))

    def test_suggested_price_never_below_floor(self):
        # a 1% target would sit under the floor
        landed = D("571.04")
        self.assertEqual(suggest_price(landed, 0.01, 0.10, 100), D("671.04"))

    def test_suggested_price_uses_target_when_above_floor(self):
        self.assertEqual(
            suggest_price(D("831.46"), 0.20, 0.10, 100), D("1039.33"))

    def test_check_floor_below(self):
        r = check_floor(900, D("831.46"), 0.10, 100)
        self.assertFalse(r.ok)
        self.assertEqual(r.floor, D("931.46"))
        self.assertEqual(r.shortfall_per_kg, D("31.46"))

    def test_check_floor_at_floor_passes(self):
        r = check_floor(D("931.46"), D("831.46"), 0.10, 100)
        self.assertTrue(r.ok)
        self.assertEqual(r.shortfall_per_kg, D("0"))


class OrderRules(unittest.TestCase):
    def test_min_quantity(self):
        self.assertTrue(meets_min_quantity(5, 5))
        self.assertFalse(meets_min_quantity(4.9, 5))
        self.assertTrue(meets_min_quantity(1, None))

    def test_basket_under_minimum(self):
        r = check_basket(9000, 12000)
        self.assertFalse(r.ok)
        self.assertEqual(r.shortfall, D("3000.00"))

    def test_basket_at_minimum(self):
        self.assertTrue(check_basket(12000, 12000).ok)


class Coordinated(unittest.TestCase):
    def test_retail_split(self):
        # 10 kg at 800, seller 10%, buyer 4%, fulfilment 300
        s = coordinated_split(800, 10, 0.10, 0.04, None, 300)
        self.assertEqual(s.seller_gross, D("8000.00"))
        self.assertEqual(s.seller_commission, D("800.00"))
        self.assertEqual(s.seller_payout, D("7200.00"))
        self.assertEqual(s.buyer_fee, D("320.00"))
        self.assertEqual(s.buyer_total, D("8620.00"))
        self.assertEqual(s.marinecatch_revenue, D("1120.00"))

    def test_commission_is_not_added_to_buyer_total(self):
        s = coordinated_split(1000, 5, 0.10, 0.03)
        self.assertEqual(s.buyer_total, s.seller_gross + s.buyer_fee)

    def test_minimum_buyer_fee_applies_to_small_orders(self):
        s = coordinated_split(500, 1, 0.10, 0.04, 50)
        self.assertEqual(s.buyer_fee, D("50.00"))

    def test_minimum_not_applied_when_fee_is_higher(self):
        s = coordinated_split(1000, 10, 0.10, 0.04, 50)
        self.assertEqual(s.buyer_fee, D("400.00"))

    def test_no_minimum_set(self):
        s = coordinated_split(500, 1, 0.10, 0.04, None)
        self.assertEqual(s.buyer_fee, D("20.00"))

    def test_payout_plus_commission_equals_gross(self):
        s = coordinated_split(733.33, 7.5, 0.10, 0.04)
        self.assertEqual(s.seller_payout + s.seller_commission, s.seller_gross)


class Traded(unittest.TestCase):
    def test_line_profit_and_margin(self):
        t = traded_line(D("1039.33"), D("831.46"), 10)
        self.assertEqual(t.line_total, D("10393.30"))
        self.assertEqual(t.cost_total, D("8314.60"))
        self.assertEqual(t.profit, D("2078.70"))
        self.assertAlmostEqual(float(t.margin), 0.20, places=3)

    def test_inputs_may_be_floats_or_strings(self):
        self.assertEqual(landed_cost_per_kg("700", "37", "0.04", "63.75"),
                         D("831.46"))


if __name__ == "__main__":
    unittest.main()