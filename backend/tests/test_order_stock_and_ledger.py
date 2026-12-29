"""Order status moves, once-only stock hold, ledger comparison. Pure Python."""
import sys
import unittest
from decimal import Decimal
from types import SimpleNamespace as NS

sys.path.insert(0, ".")
from app.services import order_rules as r
from app.services import ledger_check as lc


def order(status="confirmed", lot=7, kg=5.0, settled=None, oid=1):
    return NS(id=oid, status=status, lot_id=lot, quantity_kg=kg, stock_settled_at=settled)


class Recorder:
    def __init__(self):
        self.released, self.deducted = [], []
    def release(self, lot, kg): self.released.append((lot, kg))
    def deduct(self, lot, kg): self.deducted.append((lot, kg))


class Transitions(unittest.TestCase):
    def test_normal_path(self):
        path = ["pending_payment", "confirmed", "preparing", "dispatched", "delivered", "completed"]
        for a, b in zip(path, path[1:]):
            self.assertTrue(r.can_move(a, b), (a, b))

    def test_cannot_skip_or_go_backwards(self):
        self.assertFalse(r.can_move("pending_payment", "completed"))
        self.assertFalse(r.can_move("confirmed", "delivered"))
        self.assertFalse(r.can_move("delivered", "preparing"))
        self.assertFalse(r.can_move("completed", "cancelled"))
        self.assertFalse(r.can_move("cancelled", "confirmed"))

    def test_cancel_only_before_dispatch(self):
        for s in ("pending_payment", "confirmed", "preparing", "payment_failed"):
            self.assertTrue(r.can_cancel(s), s)
        for s in ("dispatched", "delivered", "completed", "refunded", "cancelled"):
            self.assertFalse(r.can_cancel(s), s)


class StockHold(unittest.TestCase):
    def run_status(self, o, new, rec):
        return r.apply_status_stock(o, new, rec.release, rec.deduct)

    def test_delivery_deducts_once(self):
        rec, o = Recorder(), order("dispatched")
        self.assertTrue(self.run_status(o, "delivered", rec))
        self.assertEqual(rec.deducted, [(7, 5.0)])
        self.assertEqual(rec.released, [])
        # a repeat request, or a second worker, does nothing
        self.assertFalse(self.run_status(o, "delivered", rec))
        self.assertEqual(len(rec.deducted), 1)

    def test_cancel_releases_once(self):
        rec, o = Recorder(), order("confirmed")
        self.assertTrue(self.run_status(o, "cancelled", rec))
        self.assertFalse(self.run_status(o, "cancelled", rec))
        self.assertEqual(rec.released, [(7, 5.0)])
        self.assertEqual(rec.deducted, [])

    def test_delivered_order_is_never_released_as_cancelled(self):
        rec, o = Recorder(), order("dispatched")
        self.run_status(o, "delivered", rec)
        self.assertFalse(self.run_status(o, "cancelled", rec))   # hold already ended by delivery
        self.assertEqual(rec.released, [])

    def test_cancelled_by_checkout_expiry_is_not_released_again(self):
        rec, o = Recorder(), order("cancelled", settled="2026-12-29")
        self.assertFalse(self.run_status(o, "cancelled", rec))
        self.assertEqual(rec.released, [])

    def test_other_status_moves_touch_no_stock(self):
        rec, o = Recorder(), order("confirmed")
        for new in ("preparing", "dispatched", "completed", "refunded"):
            self.assertFalse(self.run_status(o, new, rec))
        self.assertEqual((rec.released, rec.deducted), ([], []))
        self.assertIsNone(o.stock_settled_at)


class ExpectedReserved(unittest.TestCase):
    def test_only_unsettled_holding_orders_count(self):
        orders = [
            order("confirmed", lot=1, kg=5, oid=1),
            order("dispatched", lot=1, kg=2, oid=2),
            order("delivered", lot=1, kg=9, settled="x", oid=3),
            order("cancelled", lot=1, kg=4, settled="x", oid=4),
            order("pending_payment", lot=2, kg=3, oid=5),
        ]
        self.assertEqual(r.expected_reserved(orders), {1: 7.0, 2: 3.0})

    def test_lot_drift(self):
        lots = [NS(id=1, reserved_kg=16.0), NS(id=2, reserved_kg=3.0), NS(id=3, reserved_kg=0.0)]
        drift = lc.lot_reserved_drift(lots, {1: 7.0, 2: 3.0})
        self.assertEqual(drift, [(1, 16.0, 7.0)])


class Tracking(unittest.TestCase):
    def test_uses_ledger_first(self):
        self.assertEqual(r.tracking_payment_status("confirmed", "paid", 0, 1000), "paid")
        self.assertEqual(r.tracking_payment_status("confirmed", "partially_paid", 400, 1000), "partially_paid")

    def test_falls_back_to_money_received(self):
        self.assertEqual(r.tracking_payment_status("confirmed", None, 1000, 1000), "paid")
        self.assertEqual(r.tracking_payment_status("confirmed", None, 300, 1000), "partially_paid")
        self.assertEqual(r.tracking_payment_status("pending_payment", None, 0, 1000), "awaiting_payment")

    def test_cancelled_order(self):
        self.assertEqual(r.tracking_payment_status("cancelled", "open", 0, 1000), "cancelled")


class LedgerCompare(unittest.TestCase):
    def a(self, amount, status, allocated):
        return {"amount": Decimal(amount), "status": status, "allocated": Decimal(allocated)}

    def test_clean_order_has_no_issues(self):
        exp = {"sale": (Decimal("1000"), [(1, Decimal("1000"))])}
        self.assertEqual(lc.compare_order("confirmed", exp, {"sale": self.a("1000", "paid", "1000")}), [])

    def test_missing_obligation_is_repairable(self):
        exp = {"sale": (Decimal("1000"), [(1, Decimal("1000"))])}
        issues = lc.compare_order("confirmed", exp, {})
        self.assertEqual(issues[0][1], "missing_repairable")
        self.assertEqual(len(lc.repairable(issues)), 1)

    def test_missing_allocation_and_wrong_status(self):
        exp = {"sale": (Decimal("1000"), [(1, Decimal("1000"))])}
        issues = lc.compare_order("confirmed", exp, {"sale": self.a("1000", "open", "0")})
        codes = {i[1] for i in issues}
        self.assertIn("allocation_missing_repairable", codes)

    def test_over_allocation_and_amount_difference_need_a_person(self):
        exp = {"supplier_share": (Decimal("800"), [(2, Decimal("800"))])}
        issues = lc.compare_order("delivered", exp, {"supplier_share": self.a("900", "paid", "900")})
        codes = {i[1] for i in issues}
        self.assertIn("amount_differs", codes)
        self.assertIn("over_allocated", codes)
        self.assertEqual(lc.repairable(issues), [])

    def test_open_debt_on_cancelled_order(self):
        issues = lc.compare_order("cancelled", {}, {"sale": self.a("1000", "open", "0")})
        self.assertEqual(issues[0][1], "open_on_cancelled_repairable")


if __name__ == "__main__":
    unittest.main()
