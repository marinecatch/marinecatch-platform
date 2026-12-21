import unittest
from datetime import date, datetime
from decimal import Decimal

from app.services.settlement_rules import (
    split_sale, may_queue_payout, may_confirm_order,
    purchase_due_days, check_settlement_amount,
    legacy_outstanding, terms_label,
    paid_on_time, is_overdue, credit_assessment, kra_prompt_due,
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

def entry(settled=True, on_time=True, overdue=False, outstanding=0):
    return {"settled": settled, "on_time": on_time, "overdue": overdue,
            "outstanding": Decimal(outstanding)}


class Scoring(unittest.TestCase):
    def test_paid_on_time_compares_days(self):
        due = datetime(2026, 12, 10, 9, 0)
        self.assertTrue(paid_on_time(datetime(2026, 12, 10, 18, 0), due))
        self.assertFalse(paid_on_time(datetime(2026, 12, 11, 8, 0), due))
        self.assertTrue(paid_on_time(None, due))

    def test_overdue_needs_open_status_and_past_day(self):
        today = date(2026, 12, 20)
        self.assertTrue(is_overdue(datetime(2026, 12, 19), today, "open"))
        self.assertFalse(is_overdue(datetime(2026, 12, 19), today, "paid"))
        self.assertFalse(is_overdue(datetime(2026, 12, 20), today, "open"))
        self.assertFalse(is_overdue(None, today, "open"))

    def test_few_due_invoices_is_unrated(self):
        self.assertEqual(credit_assessment([entry()])["score"], "unrated")
        self.assertEqual(credit_assessment(
            [entry(), entry(settled=False, outstanding=500)])["score"], "unrated")

    def test_good_buyer_is_low_risk(self):
        result = credit_assessment([entry(), entry(), entry(settled=False, outstanding=900)])
        self.assertEqual(result["score"], "low_risk")
        self.assertEqual(result["on_time_rate"], 100.0)
        self.assertEqual(result["orders"], 3)
        self.assertEqual(result["outstanding"], 900.0)

    def test_late_or_overdue_lowers_the_score(self):
        late = [entry(), entry(on_time=False), entry()]
        self.assertEqual(credit_assessment(late)["score"], "medium_risk")
        bad = [entry()] + [entry(settled=False, overdue=True, outstanding=100)] * 3
        self.assertEqual(credit_assessment(bad)["score"], "high_risk")

    def test_kra_prompt_fires_once_on_crossing(self):
        self.assertTrue(kra_prompt_due(400000, 520000, False))
        self.assertFalse(kra_prompt_due(520000, 600000, False))
        self.assertFalse(kra_prompt_due(400000, 520000, True))
        self.assertFalse(kra_prompt_due(100000, 200000, False))

if __name__ == "__main__":
    unittest.main()