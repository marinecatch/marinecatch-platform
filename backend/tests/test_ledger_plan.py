import unittest
from decimal import Decimal
from types import SimpleNamespace

from app.services.settlement_rules import plan_order_ledger


def payment(status="paid", payout="pending"):
    return SimpleNamespace(id=1, payment_status=status, payout_status=payout,
                           total_amount=1035, supplier_amount=965)


def plan(order_status, payments, ownership="marketplace"):
    return plan_order_ledger(order_status, 1035, 965, ownership, payments)


class LedgerPlan(unittest.TestCase):
    def test_unpaid_and_undelivered_records_nothing(self):
        self.assertEqual(plan("confirmed", [payment("pending")]), {})

    def test_delivery_creates_receivable_but_no_supplier_debt(self):
        result = plan("delivered", [payment("pending")])
        self.assertEqual(result, {"sale": (Decimal("1035.00"), [])})

    def test_buyer_payment_creates_supplier_debt(self):
        result = plan("confirmed", [payment()])
        self.assertEqual(result["sale"][1], [(1, Decimal("1035.00"))])
        self.assertEqual(result["supplier_share"], (Decimal("965.00"), []))

    def test_sent_payout_settles_supplier_debt(self):
        result = plan("completed", [payment(payout="paid")])
        self.assertEqual(result["supplier_share"][1], [(1, Decimal("965.00"))])

    def test_owned_stock_has_no_supplier_share(self):
        self.assertNotIn("supplier_share", plan("completed", [payment()], "marinecatch_owned"))

    def test_cancelled_order_records_nothing(self):
        self.assertEqual(plan("cancelled", [payment()]), {})


if __name__ == "__main__":
    unittest.main()