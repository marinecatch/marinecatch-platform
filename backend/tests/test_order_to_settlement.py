"""
Order-to-settlement journeys, run against fakes: no database, no network, and
Safaricom is a stub that never moves money.

Each journey drives the REAL decision code (checkout states and release,
callback rules, order status and stock rules, ledger plan, payout rules) with
in-memory orders, lots and payments, and checks the end state. What this
cannot cover is the route glue and database behaviour (row locks, unique
constraints); tests/test_concurrency_postgres.py covers some of that when a
test database is provided.
"""
import sys
import unittest
from decimal import Decimal
from types import SimpleNamespace as NS

sys.path.insert(0, ".")
from app.services import callback_rules as cb
from app.services import checkout_service as cks
from app.services import checkout_states as cs
from app.services import ledger_check as lc
from app.services import order_rules as orr
from app.services import payout_rules as po
from app.services.settlement_rules import plan_order_ledger

K = NS(order_pending="pending_payment", order_cancelled="cancelled",
       txn_unpaid=("pending", "processing"), txn_paid="paid",
       txn_failed="failed", txn_expired="expired")


class FakeSafaricom:
    """Records requests. Never moves money. The test decides what 'comes back'."""
    def __init__(self):
        self.stk, self.b2c = [], []


class Shop:
    """A lot, a cart checkout and the payments behind it, held in memory."""
    def __init__(self, stock=10.0, price=1000):
        self.lot = NS(available=stock, reserved=0.0, sold=0.0)
        self.price = price
        self.attempt = None
        self.orders, self.txns = [], []
        self.callbacks, self.receipts = [], set()
        self.safaricom = FakeSafaricom()

    # stock, the way inventory_service moves it
    def reserve(self, kg):
        if kg > self.lot.available:
            raise ValueError("insufficient stock")
        self.lot.available -= kg
        self.lot.reserved += kg

    def release(self, lot_id, kg):
        self.lot.reserved = max(0.0, self.lot.reserved - kg)
        self.lot.available += kg

    def deduct(self, lot_id, kg):
        self.lot.reserved = max(0.0, self.lot.reserved - kg)
        self.lot.sold += kg

    def checkout(self, kgs, phone="0707939810", timing="pay_now"):
        """Validate the whole cart first; only then reserve, all or nothing."""
        if timing == "pay_now" and not cs.normalize_phone(phone):
            raise ValueError("phone required")
        if sum(kgs) > self.lot.available:
            raise ValueError("insufficient stock")          # nothing reserved
        self.attempt = NS(status=cs.CREATED, failure_reason=None,
                          stk_amount_kes=int(round(sum(kgs) * self.price)))
        for i, kg in enumerate(kgs, 1):
            self.reserve(kg)
            o = NS(id=i, lot_id=1, quantity_kg=kg, status="pending_payment",
                   total_kes=kg * self.price, updated_by=None, reserved_until="soon",
                   stock_settled_at=None, supplier=kg * self.price * 0.9)
            self.orders.append(o)
            self.txns.append(NS(order_id=i, payment_status="pending", total_amount=o.total_kes,
                                supplier_amount=o.supplier, payout_status="pending"))
        cks.move(self.attempt, cs.RESERVED)

    def send_stk(self, ok=True):
        cks.move(self.attempt, cs.STK_INITIATED)
        if not ok:
            return cks.release_core(self.attempt, self.orders, self.txns, self.release,
                                    cs.FAILED, "stk failed", K)
        self.safaricom.stk.append(self.attempt.stk_amount_kes)
        for t in self.txns:
            t.payment_status = "processing"
        cks.move(self.attempt, cs.AWAITING_PAYMENT)

    def callback(self, amount, receipt="QRS1T2U3V4", code=0, known=True):
        seen = receipt in self.receipts
        decision, why = cb.decide(
            code, receipt if code == 0 else None, amount if code == 0 else None,
            self.attempt.stk_amount_kes, seen,
            self.attempt.status if known else "none",
            [t.payment_status for t in self.txns], [o.status for o in self.orders])
        self.callbacks.append((decision, why))
        if decision == cb.APPLY:
            self.receipts.add(receipt)
            for t in self.txns:
                t.payment_status = "paid"
            for o in self.orders:
                o.status = "confirmed"
                o.reserved_until = None
            cks.move(self.attempt, cs.PAID)
        elif decision == cb.QUARANTINE:
            self.receipts.add(receipt)
            if cs.can_move(self.attempt.status, cs.RECON):
                cks.move(self.attempt, cs.RECON)
        elif decision == cb.FAILED_RESULT and self.attempt.status in cs.OPEN:
            cks.release_core(self.attempt, self.orders, self.txns, self.release,
                             cs.FAILED, "declined", K)
        return decision

    def expire(self):
        if self.attempt.status in cs.OPEN:
            return cks.release_core(self.attempt, self.orders, self.txns, self.release,
                                    cs.EXPIRED, "not paid in time", K)

    def move_orders(self, *path):
        for new in path:
            for o in self.orders:
                self.assert_can(o, new)
                orr.apply_status_stock(o, new, self.release, self.deduct)
                o.status = new

    def assert_can(self, o, new):
        if not orr.can_move(o.status, new):
            raise ValueError(f"{o.status} -> {new}")


class CheckoutJourneys(unittest.TestCase):
    def test_missing_phone_reserves_nothing(self):
        s = Shop()
        with self.assertRaises(ValueError):
            s.checkout([2, 3], phone=None)
        self.assertEqual((s.lot.available, s.lot.reserved, s.orders), (10.0, 0.0, []))

    def test_insufficient_stock_rejects_whole_cart(self):
        s = Shop(stock=4)
        with self.assertRaises(ValueError):
            s.checkout([2, 3])
        self.assertEqual((s.lot.available, s.lot.reserved), (4, 0))

    def test_stk_initiation_failure_releases_everything(self):
        s = Shop()
        s.checkout([2, 3])
        s.send_stk(ok=False)
        self.assertEqual((s.lot.available, s.lot.reserved), (10, 0))
        self.assertEqual(s.attempt.status, cs.FAILED)
        self.assertTrue(all(o.status == "cancelled" for o in s.orders))

    def test_abandoned_checkout_is_released_after_expiry(self):
        s = Shop()
        s.checkout([2, 3])
        s.send_stk()
        s.expire()
        self.assertEqual((s.lot.available, s.lot.reserved), (10, 0))
        self.assertEqual(s.attempt.status, cs.EXPIRED)
        self.assertEqual(s.expire(), None)             # a second run changes nothing
        self.assertEqual(s.lot.available, 10)


class PaymentJourneys(unittest.TestCase):
    def ready(self):
        s = Shop()
        s.checkout([2, 3])          # 5 kg x 1000 = 5000
        s.send_stk()
        return s

    def test_correct_amount_confirms_all_orders(self):
        s = self.ready()
        self.assertEqual(s.callback(5000), cb.APPLY)
        self.assertEqual(s.attempt.status, cs.PAID)
        self.assertTrue(all(o.status == "confirmed" for o in s.orders))

    def test_lower_amount_confirms_nothing_and_keeps_stock_held(self):
        s = self.ready()
        self.assertEqual(s.callback(4999), cb.QUARANTINE)
        self.assertTrue(all(o.status == "pending_payment" for o in s.orders))
        self.assertEqual(s.attempt.status, cs.RECON)
        self.assertEqual(s.lot.reserved, 5)
        s.expire()                                      # reconciliation is not auto-released
        self.assertEqual(s.lot.reserved, 5)

    def test_higher_amount_is_quarantined(self):
        s = self.ready()
        self.assertEqual(s.callback(5001), cb.QUARANTINE)
        self.assertEqual(s.attempt.status, cs.RECON)

    def test_unknown_checkout_id_is_quarantined(self):
        s = self.ready()
        self.assertEqual(s.callback(5000, known=False), cb.QUARANTINE)

    def test_duplicate_callback_changes_nothing(self):
        s = self.ready()
        s.callback(5000)
        before = [(o.status, o.stock_settled_at) for o in s.orders]
        self.assertEqual(s.callback(5000), cb.DUPLICATE)
        self.assertEqual([(o.status, o.stock_settled_at) for o in s.orders], before)

    def test_late_payment_after_expiry_goes_to_reconciliation(self):
        s = self.ready()
        s.expire()
        self.assertEqual(s.callback(5000), cb.QUARANTINE)
        self.assertEqual(s.attempt.status, cs.RECON)
        self.assertTrue(all(o.status == "cancelled" for o in s.orders))

    def test_declined_payment_releases_once(self):
        s = self.ready()
        self.assertEqual(s.callback(None, code=1032), cb.FAILED_RESULT)
        self.assertEqual((s.lot.available, s.lot.reserved), (10, 0))
        s.callback(None, code=1032)                      # repeated decline
        self.assertEqual(s.lot.available, 10)


class FullLifecycle(unittest.TestCase):
    def test_order_to_paid_supplier(self):
        s = Shop()
        s.checkout([2, 3])
        s.send_stk()
        s.callback(5000)
        s.move_orders("preparing", "dispatched", "delivered")
        # delivered fish left the lot for good, exactly once
        self.assertEqual((s.lot.available, s.lot.reserved, s.lot.sold), (5, 0, 5))
        s.move_orders("completed")
        self.assertEqual(s.lot.sold, 5)

        # the ledger now expects a buyer debt, fully paid, and the supplier's share
        for o, t in zip(s.orders, s.txns):
            plan = plan_order_ledger(o.status, o.total_kes, t.supplier_amount, "marketplace",
                                     [NS(id=1, payment_status=t.payment_status, payout_status="pending",
                                         total_amount=t.total_amount, supplier_amount=t.supplier_amount)])
            self.assertIn("sale", plan)
            self.assertIn("supplier_share", plan)
            issues = lc.compare_order(o.status, plan, {
                "sale": {"amount": plan["sale"][0], "status": "paid", "allocated": plan["sale"][0]},
                "supplier_share": {"amount": plan["supplier_share"][0], "status": "open",
                                   "allocated": Decimal("0")},
            })
            self.assertEqual(issues, [])

    def test_cancel_before_dispatch_releases_once_and_delivered_never_releases(self):
        s = Shop()
        s.checkout([2])
        s.send_stk()
        s.callback(2000)
        s.move_orders("cancelled")
        self.assertEqual((s.lot.available, s.lot.reserved), (10, 0))
        with self.assertRaises(ValueError):
            s.move_orders("cancelled")                   # already cancelled

        d = Shop()
        d.checkout([4])
        d.send_stk()
        d.callback(4000)
        d.move_orders("preparing", "dispatched", "delivered")
        with self.assertRaises(ValueError):
            d.move_orders("cancelled")
        self.assertEqual((d.lot.available, d.lot.sold), (6, 4))


class PayoutJourneys(unittest.TestCase):
    def attempt(self, status=po.SUBMITTED):
        return NS(status=status)

    def test_payout_success_then_cannot_repeat(self):
        a = self.attempt()
        action, _ = po.decide_result(a.status, 0, "RK12ABC34D", 4500, 4500, False)
        self.assertEqual(action, po.APPLY_SUCCESS)
        a.status = po.SUCCESS
        self.assertFalse(po.can_start([a.status], "paid")[0])
        self.assertEqual(po.decide_result(a.status, 0, "RK12ABC34D", 4500, 4500, False)[0], po.DUPLICATE)

    def test_timeout_is_unknown_and_blocks_retry_until_resolved(self):
        a = self.attempt(po.PENDING)
        a.status = po.classify_submit_error(TimeoutError())
        self.assertEqual(a.status, po.UNKNOWN)
        self.assertFalse(po.can_start([a.status], "processing")[0])
        po.check_move(a.status, po.FAILED)               # admin confirms nothing was sent
        a.status = po.FAILED
        self.assertTrue(po.can_start([a.status], "failed")[0])

    def test_confirmed_failure_can_be_retried_and_history_stays(self):
        history = [po.FAILED]
        self.assertTrue(po.can_start(history, "failed")[0])
        history.append(po.SUBMITTED)
        self.assertFalse(po.can_start(history, "processing")[0])
        self.assertEqual(len(history), 2)


if __name__ == "__main__":
    unittest.main()
