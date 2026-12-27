import unittest
from decimal import Decimal
from types import SimpleNamespace

from app.services import pricing_rules as r
from app.services.pricing_service import suggest_from_cost

D = Decimal


def rule(species="*", form="*", active=True, min_qty=5):
    return SimpleNamespace(species=species, product_form=form,
                           is_active=active, min_wholesale_qty=min_qty)


class ProductRules(unittest.TestCase):
    def test_default_rule_matches_anything(self):
        rules = [rule()]
        self.assertIs(r.match_product_rule(rules, "squid", "whole"), rules[0])

    def test_species_rule_beats_default(self):
        default, squid = rule(), rule("squid", min_qty=3)
        self.assertIs(r.match_product_rule([default, squid], "Squid", "whole"), squid)

    def test_species_and_form_beats_species_only(self):
        sp, both = rule("tuna", min_qty=8), rule("tuna", "loin", min_qty=2)
        picked = r.match_product_rule([rule(), sp, both], "tuna", "loin")
        self.assertIs(picked, both)

    def test_other_species_does_not_match(self):
        self.assertIsNone(r.match_product_rule([rule("tuna")], "squid", "whole"))

    def test_inactive_rule_is_ignored(self):
        self.assertIsNone(r.match_product_rule([rule(active=False)], "squid", "x"))

    def test_enum_product_form_is_accepted(self):
        class F:
            value = "loin"
        both = rule("tuna", "loin")
        self.assertIs(r.match_product_rule([both], "tuna", F()), both)


def line(candidate, retail, wholesale=None):
    return {"candidate": candidate, "retail_value": retail, "wholesale_value": wholesale}


class CartTiers(unittest.TestCase):
    def test_basket_at_the_minimum_gets_wholesale(self):
        c = r.decide_cart_tiers([line(True, 14000, 12000)], 12000)
        self.assertTrue(c.wholesale_applied)
        self.assertEqual(c.tiers, ("wholesale",))
        self.assertEqual(c.shortfall, D("0"))

    def test_basket_below_the_minimum_is_all_retail(self):
        c = r.decide_cart_tiers([line(True, 9000, 8000)], 12000)
        self.assertFalse(c.wholesale_applied)
        self.assertEqual(c.tiers, ("retail",))
        self.assertEqual(c.shortfall, D("4000.00"))

    def test_non_candidate_lines_count_at_retail_towards_the_basket(self):
        lines = [line(True, 7000, 6000), line(False, 6500)]
        c = r.decide_cart_tiers(lines, 12000)
        self.assertEqual(c.basket_total, D("12500.00"))
        self.assertEqual(c.tiers, ("wholesale", "retail"))

    def test_a_cart_with_no_wholesale_lines_has_no_shortfall(self):
        c = r.decide_cart_tiers([line(False, 3000), line(False, 2000)], 12000)
        self.assertFalse(c.wholesale_applied)
        self.assertEqual(c.shortfall, D("0"))

    def test_below_minimum_kg_line_stays_retail_in_a_wholesale_basket(self):
        lines = [line(True, 15000, 13000), line(False, 1000)]
        self.assertEqual(r.decide_cart_tiers(lines, 12000).tiers,
                         ("wholesale", "retail"))


POLICY_W = SimpleNamespace(target_margin="0.20", floor_margin="0.10",
                           min_contribution_per_kg_kes="100",
                           loss_allowance_pct="0.04", storage_days_default=3)
POLICY_R = SimpleNamespace(target_margin="0.30", floor_margin="0.10",
                           min_contribution_per_kg_kes="100",
                           loss_allowance_pct="0.04", storage_days_default=3)


def owned(purchase=None, landed=None, ownership="marinecatch_owned"):
    return SimpleNamespace(
        ownership_type=ownership, purchase_price_per_kg=purchase,
        landed_cost_per_kg=landed, cold_storage_fee_per_kg_per_day=0)


class Suggestions(unittest.TestCase):
    def test_from_landed_cost(self):
        s = suggest_from_cost(owned(landed=831.46), POLICY_W, POLICY_R)
        self.assertEqual(s["landed_cost_per_kg"], 831.46)
        self.assertEqual(s["wholesale"]["price_per_kg"], 1039.33)   # 20%
        self.assertEqual(s["retail"]["price_per_kg"], 1187.8)       # 30%
        self.assertEqual(s["wholesale"]["floor_per_kg"], 931.46)
        self.assertEqual(s["cost_source"], "set")

    def test_suggestion_is_never_below_the_floor(self):
        low = SimpleNamespace(**dict(vars(POLICY_W), target_margin="0.01"))
        s = suggest_from_cost(owned(landed=571.04), low, POLICY_R)
        self.assertEqual(s["wholesale"]["price_per_kg"], 671.04)

    def test_estimated_from_purchase_price(self):
        s = suggest_from_cost(owned(purchase=700), POLICY_W, POLICY_R,
                              lane_cost_per_kg=63.75)
        self.assertEqual(s["cost_source"], "estimated")
        self.assertGreater(s["landed_cost_per_kg"], 700)

    def test_seller_stock_has_no_suggestion(self):
        self.assertIsNone(suggest_from_cost(
            owned(purchase=700, ownership="marketplace"), POLICY_W, POLICY_R))

    def test_owned_lot_without_a_cost_has_no_suggestion(self):
        self.assertIsNone(suggest_from_cost(owned(), POLICY_W, POLICY_R))


if __name__ == "__main__":
    unittest.main()