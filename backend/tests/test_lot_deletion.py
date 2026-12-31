import unittest

from app.services.lot_deletion import build_plan, Ref


def refs(**counts):
    meta = {
        "lot_costs": ("lot_id", False), "pricing_audit": ("lot_id", True),
        "lot_temperature_readings": ("lot_id", False),
        "custody_events": ("lot_id", True), "quality_inspections": ("lot_id", True),
        "catch_images": ("lot_id", True), "catch_events": ("lot_id", True),
        "catch_drafts": ("created_inventory_lot_id", True),
        "orders": ("lot_id", True), "supplier_payments": ("lot_id", True),
        "fisher_advances": ("lot_id", True), "transport_jobs": ("lot_id", True),
        "lpo_requests": ("fulfilled_lot_id", True), "obligations": ("lot_id", True),
        "traceability_chains": ("lot_id", True),
    }
    return [Ref(t, c, n, counts.get(t, 0)) for t, (c, n) in meta.items()]


def plan(r=None, w=40.0, a=40.0, res=0.0, obl=()):
    return build_plan(r if r is not None else refs(), w, a, res, list(obl))


class LotDeletionRules(unittest.TestCase):
    def test_clean_lot_can_be_deleted(self):
        self.assertTrue(plan().allowed)

    def test_costs_and_temperatures_go_with_the_lot(self):
        p = plan(refs(lot_costs=2, lot_temperature_readings=5, pricing_audit=1))
        self.assertTrue(p.allowed)
        self.assertEqual({r.table for r in p.delete_rows},
                         {"lot_costs", "lot_temperature_readings", "pricing_audit"})

    def test_photos_and_history_are_kept_not_deleted(self):
        p = plan(refs(catch_images=3, custody_events=1, quality_inspections=1,
                      catch_events=1, catch_drafts=1))
        self.assertTrue(p.allowed)
        self.assertEqual(len(p.unlink_rows), 5)
        self.assertEqual(p.delete_rows, [])

    def test_any_order_blocks(self):
        p = plan(refs(orders=1))
        self.assertFalse(p.allowed)
        self.assertIn("orders", p.blockers[0])

    def test_money_records_block(self):
        for t in ("supplier_payments", "fisher_advances", "transport_jobs",
                  "lpo_requests", "traceability_chains"):
            self.assertFalse(plan(refs(**{t: 1})).allowed, t)

    def test_unknown_table_blocks_by_default(self):
        r = refs() + [Ref("brand_new_table", "lot_id", True, 1)]
        p = plan(r)
        self.assertFalse(p.allowed)
        self.assertIn("brand new table", p.blockers[0])

    def test_unlink_table_with_required_column_blocks(self):
        r = [Ref("catch_images", "lot_id", False, 1)]
        self.assertFalse(plan(r).allowed)

    def test_reserved_stock_blocks(self):
        self.assertFalse(plan(res=5.0).allowed)

    def test_partly_sold_or_spoiled_blocks(self):
        self.assertFalse(plan(a=30.0).allowed)
        self.assertFalse(plan(a=0.0).allowed)

    def test_float_noise_does_not_block(self):
        self.assertTrue(plan(w=40.0, a=40.0 - 1e-9).allowed)

    def test_unpaid_stock_purchase_is_cancelled_with_the_lot(self):
        p = plan(refs(obligations=1), obl=[("open", "stock_purchase", 0)])
        self.assertTrue(p.allowed)
        self.assertTrue(p.cancel_obligations)
        self.assertTrue(p.unlink_obligations)

    def test_paid_stock_purchase_blocks(self):
        p = plan(refs(obligations=1), obl=[("partially_paid", "stock_purchase", 1)])
        self.assertFalse(p.allowed)
        self.assertIn("paid", p.blockers[0])

    def test_sale_obligation_blocks(self):
        p = plan(refs(obligations=1), obl=[("open", "sale", 0)])
        self.assertFalse(p.allowed)

    def test_cancelled_obligation_is_only_unlinked(self):
        p = plan(refs(obligations=1), obl=[("cancelled", "stock_purchase", 0)])
        self.assertTrue(p.allowed)
        self.assertFalse(p.cancel_obligations)
        self.assertTrue(p.unlink_obligations)

    def test_all_reasons_are_reported(self):
        p = plan(refs(orders=2, fisher_advances=1), res=3.0)
        self.assertEqual(len(p.blockers), 3)


if __name__ == "__main__":
    unittest.main()
