import unittest
from decimal import Decimal
from types import SimpleNamespace

from app.services.pricing_service import (
    build_quote_core, order_fields, mode_for, DEFAULT_COORDINATED,
)

D = Decimal


def lot(ownership="marketplace", price=800.0, wholesale=None, weight=50.0,
        storage=0.0, handling=0.0, qa=0.0, purchase=None, landed=None):
    return SimpleNamespace(
        ownership_type=ownership, selling_price_per_kg=price,
        wholesale_price_per_kg=wholesale, weight_kg=weight,
        cold_storage_fee_per_kg_per_day=storage, handling_fee_kes=handling,
        qa_fee_kes=qa, purchase_price_per_kg=purchase,
        landed_cost_per_kg=landed,
    )


def policy(tier="retail", min_fee=None):
    d = dict(DEFAULT_COORDINATED[tier])
    d["min_fee_per_order_kes"] = min_fee
    return SimpleNamespace(**d)


class Modes(unittest.TestCase):
    def test_owned_stock_is_traded(self):
        self.assertEqual(mode_for(lot("marinecatch_owned")), "traded")
        self.assertEqual(mode_for(lot("contract_reserved")), "traded")

    def test_seller_stock_is_coordinated(self):
        self.assertEqual(mode_for(lot("marketplace")), "coordinated")
        self.assertEqual(mode_for(lot("consignment")), "coordinated")


class CoordinatedQuote(unittest.TestCase):
    def test_commission_is_charged_once(self):
        q = build_quote_core(lot(price=800), 10, "retail", policy())
        t = q["totals"]
        # buyer: 8000 + 4% fee; seller: 8000 - 10%
        self.assertEqual(t["total_buyer_pays_kes"], 8320.0)
        self.assertEqual(t["net_to_seller_kes"], 7200.0)
        self.assertEqual(t["marinecatch_revenue_kes"], 1120.0)

    def test_buyer_total_equals_seller_plus_fees_plus_fulfilment(self):
        q = build_quote_core(
            lot(price=733.5, storage=10, handling=200, qa=100, weight=40),
            7.5, "retail", policy())
        o = order_fields(q)
        self.assertAlmostEqual(
            o["total_kes"],
            o["net_to_fisher_kes"] + o["platform_fee_kes"] + o["fulfilment_kes"],
            places=2)

    def test_lot_fees_are_passed_through_at_cost(self):
        q = build_quote_core(
            lot(price=1000, storage=10, handling=400, qa=200, weight=40),
            10, "retail", policy())
        f = q["fees"]["fulfilment"]
        self.assertEqual(f["storage_fee_kes"], 100.0)
        self.assertEqual(f["handling_fee_kes"], 100.0)
        self.assertEqual(f["qa_fee_kes"], 50.0)
        self.assertEqual(f["fulfilment_kes"], 250.0)

    def test_minimum_fee_lifts_tiny_orders(self):
        q = build_quote_core(lot(price=500), 1, "retail", policy(min_fee=60))
        self.assertEqual(q["fees"]["buyer_fee"]["buyer_fee_kes"], 60.0)
        self.assertTrue(q["fees"]["buyer_fee"]["minimum_applied"])

    def test_wholesale_rate_is_lower(self):
        q = build_quote_core(lot(price=1000, wholesale=900), 20, "wholesale",
                             policy("wholesale"))
        self.assertEqual(q["price_tier"], "wholesale")
        self.assertEqual(q["price_per_kg"], 900.0)
        self.assertEqual(q["fees"]["buyer_fee"]["buyer_fee_kes"], 540.0)  # 3%


class TierFallback(unittest.TestCase):
    def test_wholesale_without_a_wholesale_price_uses_retail(self):
        q = build_quote_core(lot(price=1000, wholesale=None), 10, "wholesale",
                             policy())
        self.assertEqual(q["price_tier"], "retail")
        self.assertEqual(q["price_per_kg"], 1000.0)


class TradedQuote(unittest.TestCase):
    def test_owned_stock_price_is_all_in(self):
        q = build_quote_core(
            lot("marinecatch_owned", price=1040, storage=10, handling=500,
                qa=100, purchase=700, landed=831.46),
            10, "retail", None)
        t = q["totals"]
        self.assertEqual(t["total_buyer_pays_kes"], 10400.0)
        self.assertEqual(t["net_to_seller_kes"], 0.0)
        self.assertEqual(q["fees"]["total_fees_kes"], 0.0)
        # profit against landed cost: 10400 - 8314.60
        self.assertEqual(t["marinecatch_margin_kes"], 2085.4)

    def test_cost_snapshot_prefers_landed_cost(self):
        q = build_quote_core(
            lot("marinecatch_owned", price=1040, purchase=700, landed=831.46),
            1, "retail", None)
        self.assertEqual(q["unit_cost_per_kg"], 831.46)

    def test_cost_snapshot_falls_back_to_purchase_price(self):
        q = build_quote_core(
            lot("marinecatch_owned", price=1040, purchase=700), 1, "retail", None)
        self.assertEqual(q["unit_cost_per_kg"], 700.0)


class QuoteMatchesOrder(unittest.TestCase):
    """The quote a buyer sees is exactly what the order stores."""
    def test_parity(self):
        for ownership, pol in (("marketplace", policy()),
                               ("marinecatch_owned", None)):
            q = build_quote_core(lot(ownership, price=812.5, weight=30,
                                     storage=10, handling=120),
                                 6.3, "retail", pol)
            o = order_fields(q)
            self.assertEqual(o["total_kes"], q["total_buyer_pays_kes"])
            self.assertEqual(o["total_kes"], q["totals"]["total_buyer_pays_kes"])

    def test_old_response_keys_still_present(self):
        q = build_quote_core(lot(), 5, "retail", policy())
        for key in ("quantity_kg", "price_per_kg", "fish_value_kes",
                    "ownership_type", "fees", "totals", "total_buyer_pays_kes"):
            self.assertIn(key, q)
        for key in ("commission", "storage", "handling", "qa", "logistics",
                    "total_fees_kes"):
            self.assertIn(key, q["fees"])


if __name__ == "__main__":
    unittest.main()