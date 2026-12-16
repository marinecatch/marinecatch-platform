import unittest

from app.services.settlement_rules import split_sale, may_queue_payout, may_confirm_order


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


if __name__ == "__main__":
    unittest.main()