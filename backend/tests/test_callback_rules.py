"""What an M-Pesa callback may do. Pure Python: no database, no Safaricom."""
import sys
import unittest

sys.path.insert(0, ".")
from app.services import callback_rules as r


def decide(**kw):
    base = dict(result_code=0, receipt="QAB1C2D3E4", paid_amount=1500, expected_amount=1500,
                receipt_seen=False, attempt_status="awaiting_payment",
                txn_statuses=["processing", "processing"],
                order_statuses=["pending_payment", "pending_payment"])
    base.update(kw)
    return r.decide(**base)


class Callbacks(unittest.TestCase):
    def test_correct_amount_confirms(self):
        self.assertEqual(decide()[0], r.APPLY)

    def test_decimal_amount_that_equals_expected_confirms(self):
        self.assertEqual(decide(paid_amount=1500.0)[0], r.APPLY)

    def test_lower_amount_is_quarantined_not_paid(self):
        d, why = decide(paid_amount=1499)
        self.assertEqual(d, r.QUARANTINE)
        self.assertIn("Underpaid", why)

    def test_higher_amount_is_quarantined(self):
        d, why = decide(paid_amount=1501)
        self.assertEqual(d, r.QUARANTINE)
        self.assertIn("Overpaid", why)

    def test_unknown_checkout_id_is_quarantined(self):
        d, why = decide(attempt_status="none", txn_statuses=[], order_statuses=[])
        self.assertEqual(d, r.QUARANTINE)
        self.assertIn("No payment record", why)

    def test_repeat_receipt_changes_nothing(self):
        self.assertEqual(decide(receipt_seen=True)[0], r.DUPLICATE)

    def test_repeat_wins_even_if_attempt_is_already_paid(self):
        self.assertEqual(decide(receipt_seen=True, attempt_status="paid")[0], r.DUPLICATE)

    def test_different_receipt_for_a_paid_checkout_is_a_second_payment(self):
        d, why = decide(attempt_status="paid")
        self.assertEqual(d, r.QUARANTINE)
        self.assertIn("Second payment", why)

    def test_payment_after_expiry_goes_to_reconciliation_path(self):
        for st in ("expired", "failed", "reconciliation_required"):
            self.assertEqual(decide(attempt_status=st)[0], r.QUARANTINE, st)

    def test_missing_receipt_or_amount_is_quarantined(self):
        self.assertEqual(decide(receipt=None)[0], r.QUARANTINE)
        self.assertEqual(decide(paid_amount=None)[0], r.QUARANTINE)

    def test_cancelled_order_is_not_confirmed(self):
        self.assertEqual(decide(order_statuses=["pending_payment", "cancelled"])[0], r.QUARANTINE)

    def test_failed_result_is_not_a_quarantine(self):
        self.assertEqual(decide(result_code=1032, receipt=None, paid_amount=None)[0], r.FAILED_RESULT)

    def test_older_checkout_without_attempt(self):
        self.assertEqual(decide(attempt_status=None, txn_statuses=["processing"],
                                order_statuses=["pending_payment"], paid_amount=1500)[0], r.APPLY)
        self.assertEqual(decide(attempt_status=None, txn_statuses=["expired"],
                                order_statuses=["pending_payment"])[0], r.QUARANTINE)


if __name__ == "__main__":
    unittest.main()
