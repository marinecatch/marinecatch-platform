import sys
import unittest

sys.path.insert(0, ".")
from app.services import payment_terms as pt
from app.services import buyer_faq


class PayOnDelivery(unittest.TestCase):
    def test_small_order_may_pay_on_delivery(self):
        o = pt.payment_options(8000, True, 0, pod_max_kes=10000)
        self.assertTrue(o["pay_on_delivery"])
        self.assertIsNone(o["reason"])

    def test_exactly_at_limit_is_allowed(self):
        self.assertTrue(pt.payment_options(10000, True, 0, pod_max_kes=10000)["pay_on_delivery"])

    def test_large_order_must_pay_now(self):
        o = pt.payment_options(10001, True, 0, pod_max_kes=10000)
        self.assertFalse(o["pay_on_delivery"])
        self.assertTrue(o["pay_now"])
        self.assertIn("10,000", o["reason"])

    def test_credit_buyer_is_not_held_to_the_limit(self):
        self.assertTrue(pt.payment_options(250000, True, 14, pod_max_kes=10000)["pay_on_delivery"])
        self.assertTrue(pt.payment_options(250000, False, 0, pod_max_kes=10000)["pay_on_delivery"])

    def test_unset_prepayment_flag_does_not_count_as_approved(self):
        self.assertFalse(pt.payment_options(50000, None, None, pod_max_kes=10000)["pay_on_delivery"])

    def test_defaults_are_used_without_settings(self):
        self.assertEqual(pt.get_limits()[0], 10000)


class Wording(unittest.TestCase):
    def test_faq_states_the_rule_with_numbers(self):
        text = buyer_faq.FAQ_TEXT["payment"]
        self.assertIn("KES 10,000", text)
        self.assertIn("50%", text)
        self.assertIn("M-Pesa", text)


if __name__ == "__main__":
    unittest.main()
