import unittest

from app.services.settlement_rules import (
    split_sale, may_queue_payout, may_confirm_order,
    purchase_due_days, check_settlement_amount,
    legacy_outstanding, terms_label,
)


class SettlementRules(unittest.TestCase):
    def test_owned_stock_owes_no_supplier_share(self):
        for ownership in ("marinecatch_owned", "contract_reserved"):
            self.assertEqual(split_sale(ownership, 1035, 965, 35), (0.0, 1035))

    def test_facilitated_stock_owes_the_supplier(self):
        for ownership in ("marketplace", "consignment"):
            self.assertEqual(split_sale(ownership, 1035, 965, 35), (965, 35))

    def test_sent_payout_is_never_requeued(self):
        for status in ("paid", "processing", "on_hold"):
            self.assertFalse(may_queue_payout(965, status, "delivered"))

    def test_payout_queued_only_when_due(self):
        self.assertTrue(may_queue_payout(965, "pending", "confirmed"))
        self.assertFalse(may_queue_payout(0, "not_applicable", "confirmed"))
        self.assertFalse(may_queue_payout(965, "pending", "cancelled"))

    def test_payment_never_rewinds_an_order(self):
        self.assertTrue(may_confirm_order("pending_payment"))
        for status in ("dispatched", "delivered", "completed", "cancelled"):
            self.assertFalse(may_confirm_order(status))

class PurchaseRules(unittest.TestCase):
    def test_terms(self):
        self.assertIsNone(purchase_due_days("paid"))
        self.assertEqual(purchase_due_days("immediate"), 0)
        self.assertEqual(purchase_due_days("net_14"), 14)
        with self.assertRaises(ValueError):
            purchase_due_days("net_99")

    def test_payment_amount_limits(self):
        self.assertEqual(str(check_settlement_amount(500, 1000)), "500.00")
        self.assertEqual(str(check_settlement_amount(1000, 1000)), "1000.00")
        for bad in (0, -5, 1000.01):
            with self.assertRaises(ValueError):
                check_settlement_amount(bad, 1000)

class LegacyAndLabels(unittest.TestCase):
    def test_legacy_outstanding(self):
        self.assertEqual(str(legacy_outstanding(1000, 400)), "600.00")
        self.assertIsNone(legacy_outstanding(1000, 1000))
        self.assertIsNone(legacy_outstanding(1000, 1200))

    def test_terms_label(self):
        self.assertIsNone(terms_label(None))
        self.assertEqual(terms_label(0), "immediate")
        self.assertEqual(terms_label(14), "net_14")


if __name__ == "__main__":
    unittest.main()