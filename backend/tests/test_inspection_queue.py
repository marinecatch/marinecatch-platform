"""
Guards for the inspection queue (GET /compliance/inspections/pending).

The queue once went completely empty because it used "id NOT IN (list of
inspected lot ids)" and the list held NULL: inspections of catch drafts are
saved with lot_id NULL, and NOT IN against a list containing NULL matches no
rows at all. These tests keep that from coming back.

Part 1 runs everywhere. Part 2 (database) is in test_inspection_queue_postgres.py.
"""
import ast
import pathlib
import unittest

SRC = pathlib.Path(__file__).resolve().parents[1] / "app/api/v1/routes/compliance.py"


def _function(name):
    tree = ast.parse(SRC.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"{name} not found")


class PendingQueueQueryShape(unittest.TestCase):
    def setUp(self):
        self.fn = _function("pending_inspections")
        self.text = ast.get_source_segment(SRC.read_text(), self.fn)

    def test_no_not_in_over_inspection_lot_ids(self):
        for node in ast.walk(self.fn):
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Invert):
                call = node.operand
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute):
                    self.assertNotEqual(
                        call.func.attr, "in_",
                        "NOT IN over QualityInspection.lot_id returns nothing when "
                        "the list holds NULL (draft inspections). Use NOT EXISTS.")

    def test_uses_exists_check(self):
        self.assertIn(".exists()", self.text)

    def test_does_not_load_all_inspected_ids_into_python(self):
        self.assertNotIn("QualityInspection.lot_id).all()", self.text)

    def test_reports_live_lots_that_skipped_inspection(self):
        self.assertIn("live_without_inspection", self.text)


class VisibilityRule(unittest.TestCase):
    """Who goes to the inspection queue and who goes straight on sale."""

    def test_fisher_and_supplier_stock_waits_for_inspection(self):
        from app.services.listing_rules import initial_visibility
        self.assertEqual(initial_visibility("marketplace"), "private")
        self.assertEqual(initial_visibility("consignment"), "private")

    def test_stock_bought_by_marinecatch_is_on_sale_at_once(self):
        from app.services.listing_rules import initial_visibility
        self.assertEqual(initial_visibility("marinecatch_owned"), "public")
        self.assertEqual(initial_visibility("contract_reserved"), "public")

    def test_accepts_enum_members(self):
        from app.services.listing_rules import initial_visibility

        class Own:
            value = "marketplace"
        self.assertEqual(initial_visibility(Own()), "private")

    def test_route_uses_the_rule(self):
        inv = pathlib.Path(__file__).resolve().parents[1] / "app/api/v1/routes/inventory.py"
        self.assertIn("listing_rules.initial_visibility(ownership_type)", inv.read_text())


class ListingTypeRule(unittest.TestCase):
    def test_fisher_and_supplier_limited_to_inspected_types(self):
        inv = pathlib.Path(__file__).resolve().parents[1] / "app/api/v1/routes/inventory.py"
        text = inv.read_text()
        self.assertIn('ownership_type not in ("marketplace", "consignment")', text)
        self.assertIn('current_user.role != "admin"', text)


if __name__ == "__main__":
    unittest.main()
