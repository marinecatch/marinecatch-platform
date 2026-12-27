import unittest
from decimal import Decimal

from app.services.pricing_admin_rules import validate_policy_update

D = Decimal
TRADED = {"target_margin": 0.20, "floor_margin": 0.10}
COORD = {"seller_commission": 0.10, "buyer_fee": 0.04, "min_fee_per_order_kes": 60}


class PolicyEdits(unittest.TestCase):
    def test_valid_traded_edit(self):
        out = validate_policy_update("traded", TRADED, {"target_margin": 0.22})
        self.assertEqual(out, {"target_margin": D("0.22")})

    def test_valid_coordinated_edit(self):
        out = validate_policy_update("coordinated", COORD,
                                     {"buyer_fee": 0.05, "min_fee_per_order_kes": 80})
        self.assertEqual(out["buyer_fee"], D("0.05"))
        self.assertEqual(out["min_fee_per_order_kes"], D("80"))

    def test_field_from_the_other_mode_is_refused(self):
        with self.assertRaises(ValueError):
            validate_policy_update("traded", TRADED, {"buyer_fee": 0.03})
        with self.assertRaises(ValueError):
            validate_policy_update("coordinated", COORD, {"target_margin": 0.2})

    def test_logistics_is_not_editable_yet(self):
        with self.assertRaises(ValueError):
            validate_policy_update("logistics", {}, {"buyer_fee": 0.01})

    def test_margin_must_be_a_fraction_not_a_percent(self):
        with self.assertRaises(ValueError):
            validate_policy_update("traded", TRADED, {"target_margin": 20})

    def test_negative_values_are_refused(self):
        with self.assertRaises(ValueError):
            validate_policy_update("coordinated", COORD, {"buyer_fee": -0.01})

    def test_floor_cannot_exceed_target(self):
        with self.assertRaises(ValueError):
            validate_policy_update("traded", TRADED, {"floor_margin": 0.25})
        with self.assertRaises(ValueError):
            validate_policy_update("traded", TRADED, {"target_margin": 0.05})

    def test_raising_both_together_is_fine(self):
        out = validate_policy_update("traded", TRADED,
                                     {"floor_margin": 0.25, "target_margin": 0.30})
        self.assertEqual(out["floor_margin"], D("0.25"))

    def test_minimum_fee_and_basket_can_be_cleared(self):
        self.assertIsNone(validate_policy_update(
            "coordinated", COORD, {"min_fee_per_order_kes": None})["min_fee_per_order_kes"])
        self.assertIsNone(validate_policy_update(
            "traded", TRADED, {"min_basket_kes": ""})["min_basket_kes"])

    def test_a_margin_cannot_be_cleared(self):
        with self.assertRaises(ValueError):
            validate_policy_update("traded", TRADED, {"target_margin": None})

    def test_storage_days_must_be_a_whole_number(self):
        self.assertEqual(
            validate_policy_update("traded", TRADED, {"storage_days_default": 4})
            ["storage_days_default"], 4)
        with self.assertRaises(ValueError):
            validate_policy_update("traded", TRADED, {"storage_days_default": 2.5})

    def test_text_is_refused(self):
        with self.assertRaises(ValueError):
            validate_policy_update("traded", TRADED, {"target_margin": "abc"})


if __name__ == "__main__":
    unittest.main()