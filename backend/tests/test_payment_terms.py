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


class OtherRoutesRules(unittest.TestCase):
    def test_terms_text_small_order(self):
        self.assertIn("pay on delivery", pt.order_terms_text(8000, True, 0).lower())

    def test_terms_text_large_order_says_up_front(self):
        t = pt.order_terms_text(25000, True, 0)
        self.assertIn("up front", t)
        self.assertIn("10,000", t)

    def test_terms_text_credit_buyer(self):
        self.assertIn("agreed payment terms", pt.order_terms_text(250000, True, 14))

    def test_gate_blocks_large_unpaid_order(self):
        msg = pt.confirm_gate("pending_payment", 25000, True, 0)
        self.assertTrue(msg.startswith("PREPAYMENT_REQUIRED"))

    def test_gate_lets_small_order_through(self):
        self.assertIsNone(pt.confirm_gate("pending_payment", 9000, True, 0))

    def test_gate_exempts_credit_buyer(self):
        self.assertIsNone(pt.confirm_gate("pending_payment", 90000, True, 7))
        self.assertIsNone(pt.confirm_gate("pending_payment", 90000, False, 0))

    def test_gate_accepts_written_reason_only(self):
        self.assertIsNone(pt.confirm_gate(
            "pending_payment", 25000, True, 0, "50% deposit received, ref ABC"))
        self.assertTrue(pt.confirm_gate("pending_payment", 25000, True, 0, "   "))

    def test_gate_only_applies_to_unpaid_orders(self):
        self.assertIsNone(pt.confirm_gate("paid", 25000, True, 0))
        self.assertIsNone(pt.confirm_gate("preparing", 25000, True, 0))

    def test_gate_accepts_enum_like_status(self):
        class S:
            value = "pending_payment"
        self.assertTrue(pt.confirm_gate(S(), 25000, True, 0))


if __name__ == "__main__":
    unittest.main()
