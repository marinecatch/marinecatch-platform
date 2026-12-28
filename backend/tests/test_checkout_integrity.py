"""Checkout attempt rules. Pure Python: no database needed."""
import sys
import unittest
from types import SimpleNamespace as NS

sys.path.insert(0, ".")
from app.services import checkout_states as cs
from app.services import checkout_service as cks

K = NS(order_pending="PENDING", order_cancelled="CANCELLED",
       txn_unpaid=("PENDING", "PROCESSING"), txn_paid="PAID",
       txn_failed="FAILED", txn_expired="EXPIRED")


def mk(status=cs.RESERVED, n=2, txn="PROCESSING", order="PENDING"):
    a = NS(status=status, failure_reason=None)
    orders = [NS(id=i, lot_id=100 + i, quantity_kg=5.0 + i, status=order,
                 updated_by=None, reserved_until="soon") for i in range(1, n + 1)]
    txns = [NS(order_id=o.id, payment_status=txn) for o in orders]
    return a, orders, txns


class Transitions(unittest.TestCase):
    def test_happy_path(self):
        for a, b in [(cs.CREATED, cs.RESERVED), (cs.RESERVED, cs.STK_INITIATED),
                     (cs.STK_INITIATED, cs.AWAITING_PAYMENT), (cs.AWAITING_PAYMENT, cs.PAID)]:
            self.assertTrue(cs.can_move(a, b), (a, b))

    def test_paid_is_final(self):
        for b in (cs.FAILED, cs.EXPIRED, cs.RESERVED, cs.RECON):
            self.assertFalse(cs.can_move(cs.PAID, b))

    def test_cannot_skip_reservation(self):
        self.assertFalse(cs.can_move(cs.CREATED, cs.STK_INITIATED))
        with self.assertRaises(cs.IllegalTransition):
            cs.check_move(cs.CREATED, cs.PAID)

    def test_expired_and_failed_can_only_go_to_reconciliation(self):
        self.assertTrue(cs.can_move(cs.EXPIRED, cs.RECON))
        self.assertTrue(cs.can_move(cs.FAILED, cs.RECON))
        self.assertFalse(cs.can_move(cs.EXPIRED, cs.RESERVED))


class Phone(unittest.TestCase):
    def test_formats(self):
        for raw in ("0707939810", "+254707939810", "254707939810", "0107939810"):
            self.assertTrue(cs.normalize_phone(raw).startswith("254"), raw)
        self.assertEqual(cs.normalize_phone("0707939810"), "254707939810")

    def test_rejects_bad(self):
        for raw in (None, "", "123", "0207939810", "07079398", "abc", "25470793981011"):
            self.assertIsNone(cs.normalize_phone(raw), raw)


class Fingerprint(unittest.TestCase):
    def item(self, lot, kg):
        return NS(lot_id=lot, quantity_kg=kg)

    def test_same_cart_any_order_same_fingerprint(self):
        a = cs.fingerprint([self.item(1, 5), self.item(2, 3)], "pay_now", 9)
        b = cs.fingerprint([self.item(2, 3), self.item(1, 5)], "pay_now", 9)
        self.assertEqual(a, b)

    def test_different_cart_buyer_or_timing_differs(self):
        base = cs.fingerprint([self.item(1, 5)], "pay_now", 9)
        self.assertNotEqual(base, cs.fingerprint([self.item(1, 6)], "pay_now", 9))
        self.assertNotEqual(base, cs.fingerprint([self.item(1, 5)], "pay_now", 10))
        self.assertNotEqual(base, cs.fingerprint([self.item(1, 5)], "pay_on_delivery", 9))


class Release(unittest.TestCase):
    def run_release(self, a, orders, txns, final=cs.FAILED):
        calls = []
        out = cks.release_core(a, orders, txns, lambda lot, kg: calls.append((lot, kg)),
                               final, "why", K)
        return out, calls

    def test_failed_stk_gives_back_every_line_once(self):
        a, orders, txns = mk(cs.STK_INITIATED)
        out, calls = self.run_release(a, orders, txns)
        self.assertEqual(out, [1, 2])
        self.assertEqual(calls, [(101, 6.0), (102, 7.0)])
        self.assertEqual(a.status, cs.FAILED)
        self.assertTrue(all(o.status == "CANCELLED" for o in orders))
        self.assertTrue(all(t.payment_status == "FAILED" for t in txns))
        self.assertTrue(all(o.reserved_until is None for o in orders))

    def test_abandoned_checkout_expires_and_releases(self):
        a, orders, txns = mk(cs.AWAITING_PAYMENT)
        _, calls = self.run_release(a, orders, txns, cs.EXPIRED)
        self.assertEqual(len(calls), 2)
        self.assertEqual(a.status, cs.EXPIRED)
        self.assertTrue(all(t.payment_status == "EXPIRED" for t in txns))

    def test_second_release_does_nothing(self):
        a, orders, txns = mk(cs.AWAITING_PAYMENT)
        self.run_release(a, orders, txns, cs.EXPIRED)
        # a repeat (second worker, or retry) must not give stock back again
        a.status = cs.AWAITING_PAYMENT
        _, calls = self.run_release(a, orders, txns, cs.EXPIRED)
        self.assertEqual(calls, [])

    def test_paid_payment_is_never_released(self):
        a, orders, txns = mk(cs.AWAITING_PAYMENT)
        txns[0].payment_status = "PAID"
        out, calls = self.run_release(a, orders, txns)
        self.assertEqual((out, calls), ([], []))
        self.assertEqual(a.status, cs.RECON)
        self.assertTrue(all(o.status == "PENDING" for o in orders))

    def test_only_pending_orders_are_cancelled(self):
        a, orders, txns = mk(cs.AWAITING_PAYMENT)
        orders[0].status = "CONFIRMED"
        out, calls = self.run_release(a, orders, txns)
        self.assertEqual(out, [2])
        self.assertEqual(calls, [(102, 7.0)])
        self.assertEqual(orders[0].status, "CONFIRMED")


if __name__ == "__main__":
    unittest.main()
