"""Approved wholesale buyers see their wholesale price on the browse page."""
import pathlib
import unittest
from types import SimpleNamespace
from unittest import mock

from app.services import buyer_price_view, pricing_service

ROOT = pathlib.Path(__file__).resolve().parents[2]


def lot(i, sell, whole):
    return SimpleNamespace(id=i, species="tuna", product_form=None,
                           selling_price_per_kg=sell, wholesale_price_per_kg=whole)


class WholesaleFields(unittest.TestCase):
    def test_fields(self):
        f = buyer_price_view.wholesale_fields(1000, 850, 5, 12000)
        self.assertEqual(f["price_tier"], "wholesale")
        self.assertEqual(f["wholesale_price_per_kg"], 850.0)
        self.assertEqual(f["wholesale_min_kg"], 5.0)
        self.assertEqual(f["wholesale_min_basket_kes"], 12000.0)
        self.assertEqual(f["wholesale_saving_per_kg"], 150.0)

    def test_saving_never_negative(self):
        f = buyer_price_view.wholesale_fields(800, 900, 5, 12000)
        self.assertEqual(f["wholesale_saving_per_kg"], 0.0)


class BrowseInfo(unittest.TestCase):
    def run_info(self, approved, lots):
        with mock.patch.object(pricing_service, "is_wholesale_approved", return_value=approved), \
             mock.patch.object(pricing_service, "_product_rules", return_value=[]), \
             mock.patch.object(pricing_service, "wholesale_min_basket", return_value=12000):
            return pricing_service.browse_wholesale_info(object(), 7, lots)

    def test_not_approved_gets_nothing(self):
        self.assertEqual(self.run_info(False, [lot(1, 1000, 850)]), {})

    def test_approved_gets_only_lots_with_wholesale_price(self):
        out = self.run_info(True, [lot(1, 1000, 850), lot(2, 900, None)])
        self.assertEqual(list(out), [1])
        self.assertEqual(out[1]["wholesale_price_per_kg"], 850.0)
        self.assertEqual(out[1]["wholesale_min_kg"], 5.0)  # default when no rule

    def test_empty_lots(self):
        self.assertEqual(self.run_info(True, []), {})


class SourceGuards(unittest.TestCase):
    def test_browse_route_reads_optional_user(self):
        src = (ROOT / "backend/app/api/v1/routes/inventory.py").read_text()
        i = src.index("def browse_inventory")
        head = src[i:i + 900]
        self.assertIn("get_optional_user", head)
        self.assertIn("browse_wholesale_info", src[i:i + 2500])

    def test_buyer_page_sends_token_and_shows_wholesale(self):
        html = (ROOT / "frontend/buyer/index.html").read_text()
        i = html.index("async function loadInventory")
        body = html[i:i + 4000]
        self.assertIn("Authorization", body)
        self.assertIn("wholesale_price_per_kg", body)


if __name__ == "__main__":
    unittest.main()
