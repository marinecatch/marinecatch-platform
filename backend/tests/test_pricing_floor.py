import types
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

try:
    from fastapi import HTTPException
except ImportError:  # lets the test run where fastapi is not installed
    import sys
    import types

    class HTTPException(Exception):
        def __init__(self, status_code, detail=None):
            self.status_code, self.detail = status_code, detail

    _stub = types.ModuleType("fastapi")
    _stub.HTTPException = HTTPException
    sys.modules["fastapi"] = _stub

from app.services import pricing_service as ps

D = Decimal

POLICY = SimpleNamespace(floor_margin="0.10", min_contribution_per_kg_kes="100",
                         loss_allowance_pct="0.04", storage_days_default=3)


def lot(ownership="marinecatch_owned", purchase=700, landed=None,
        storage_fee=0, min_price=None, lot_id=None):
    return SimpleNamespace(
        id=lot_id, lot_number="L1", ownership_type=ownership,
        purchase_price_per_kg=purchase, landed_cost_per_kg=landed,
        cold_storage_fee_per_kg_per_day=storage_fee, min_price_per_kg=min_price)


class Evaluate(unittest.TestCase):
    def test_landed_cost_set_on_the_lot_is_used(self):
        r = ps.evaluate_price(lot(landed=831.46), 900, POLICY)
        self.assertEqual(r["cost_source"], "set")
        self.assertEqual(r["floor_per_kg"], 931.46)
        self.assertFalse(r["ok"])
        self.assertEqual(r["shortfall_per_kg"], 31.46)

    def test_at_the_floor_is_ok(self):
        self.assertTrue(ps.evaluate_price(lot(landed=831.46), 931.46, POLICY)["ok"])

    def test_cost_is_estimated_from_the_purchase_price(self):
        # 700 + 3 days x 10 = 730; /0.96 = 760.42; + lane 63.75 = 824.17
        r = ps.evaluate_price(lot(purchase=700, storage_fee=10), 1000, POLICY,
                              lane_cost_per_kg=63.75)
        self.assertEqual(r["cost_source"], "estimated")
        self.assertEqual(r["cost_per_kg"], 824.17)
        self.assertEqual(r["floor_per_kg"], 924.17)  # cost + 100 beats 10% margin
        self.assertTrue(r["ok"])

    def test_per_kg_lot_costs_raise_the_estimate(self):
        a = ps.evaluate_price(lot(storage_fee=10), 1000, POLICY, 63.75, 0)
        b = ps.evaluate_price(lot(storage_fee=10), 1000, POLICY, 63.75, 37)
        self.assertGreater(b["cost_per_kg"], a["cost_per_kg"])

    def test_seller_stock_has_no_cost_floor(self):
        r = ps.evaluate_price(lot("marketplace", purchase=None), 10, POLICY)
        self.assertFalse(r["applies"])

    def test_lot_minimum_price_applies_to_seller_stock(self):
        r = ps.evaluate_price(lot("marketplace", purchase=None, min_price=600),
                              550, POLICY)
        self.assertTrue(r["applies"])
        self.assertFalse(r["ok"])
        self.assertEqual(r["floor_per_kg"], 600.0)

    def test_higher_of_cost_floor_and_lot_minimum_wins(self):
        r = ps.evaluate_price(lot(landed=831.46, min_price=1200), 1100, POLICY)
        self.assertEqual(r["floor_per_kg"], 1200.0)

    def test_owned_lot_without_any_cost_is_not_checked(self):
        r = ps.evaluate_price(lot(purchase=None), 100, POLICY)
        self.assertFalse(r["applies"])


class Enforce(unittest.TestCase):
    def run_enforce(self, mode, user_role="admin", reason=None, lot_id=None):
        below = {"applies": True, "ok": False, "floor_per_kg": 931.46,
                 "price_per_kg": 900.0, "shortfall_per_kg": 31.46,
                 "cost_per_kg": 831.46, "cost_source": "set"}
        db = mock.Mock()
        user = SimpleNamespace(id=7, role=user_role)
        # stand-in for the PricingAudit model so no database code is needed
        import sys
        stub = types.ModuleType("app.models.pricing")
        stub.PricingAudit = lambda **kw: SimpleNamespace(**kw)
        with mock.patch.dict(sys.modules, {"app.models": types.ModuleType("app.models"),
                                           "app.models.pricing": stub}), \
             mock.patch.object(ps, "enforcement_mode", return_value=mode), \
             mock.patch.object(ps, "check_price", return_value=dict(below)):
            result = ps.enforce_price(db, lot(lot_id=lot_id), 900, user=user,
                                      override_reason=reason, old_price=1000)
        return result, db

    def test_off_does_nothing(self):
        result, db = self.run_enforce("off")
        self.assertTrue(result["ok"])
        db.add.assert_not_called()

    def test_warn_allows_and_returns_a_warning(self):
        result, _ = self.run_enforce("warn")
        self.assertIn("below the floor", result["price_warning"])

    def test_warn_records_an_audit_row_when_the_lot_exists(self):
        _, db = self.run_enforce("warn", lot_id=5)
        db.add.assert_called_once()
        row = db.add.call_args[0][0]
        self.assertEqual(row.lot_id, 5)
        self.assertEqual(row.approved_by, 7)
        self.assertIn("WARNING", row.reason)

    def test_warn_defers_the_audit_row_for_a_new_lot(self):
        result, db = self.run_enforce("warn", lot_id=None)
        db.add.assert_not_called()
        self.assertIn("_audit", result)

    def test_enforce_blocks_below_floor(self):
        with self.assertRaises(HTTPException) as cm:
            self.run_enforce("enforce")
        self.assertEqual(cm.exception.status_code, 400)

    def test_enforce_blocks_an_admin_without_a_reason(self):
        with self.assertRaises(HTTPException):
            self.run_enforce("enforce", reason="  ")

    def test_enforce_blocks_a_non_admin_even_with_a_reason(self):
        with self.assertRaises(HTTPException):
            self.run_enforce("enforce", user_role="fisher", reason="please")

    def test_enforce_lets_an_admin_override_with_a_reason(self):
        result, db = self.run_enforce("enforce", reason="clearance, 2 days old",
                                      lot_id=5)
        self.assertTrue(result["overridden"])
        row = db.add.call_args[0][0]
        self.assertIn("OVERRIDE", row.reason)
        self.assertIn("clearance", row.reason)

    def test_a_price_above_the_floor_passes_in_enforce_mode(self):
        ok = {"applies": True, "ok": True}
        with mock.patch.object(ps, "enforcement_mode", return_value="enforce"), \
             mock.patch.object(ps, "check_price", return_value=ok):
            self.assertTrue(ps.enforce_price(mock.Mock(), lot(), 1200)["ok"])


if __name__ == "__main__":
    unittest.main()