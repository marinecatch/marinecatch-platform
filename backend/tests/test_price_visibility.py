import ast
import pathlib
import unittest

from app.services import price_visibility as pv

LISTED = [{"species": "tuna", "platform_avg_kes": 1500}]
PAYOUT = [{"species": "tuna", "payout_avg_kes": 1100}]
BMU = [{"species": "tuna", "avg_kes": 700}]


class WhoSeesWhat(unittest.TestCase):
    def test_buyer_sees_listed_prices_only(self):
        out = pv.shape(pv.view_for("buyer"), LISTED, PAYOUT, BMU)
        self.assertEqual(set(out), {"view", "platform_prices"})

    def test_sellers_see_payouts_only(self):
        for role in ("fisher", "supplier", "partner", "coordinator"):
            out = pv.shape(pv.view_for(role), LISTED, PAYOUT, BMU)
            self.assertEqual(set(out), {"view", "payout_prices"}, role)

    def test_admin_sees_everything(self):
        out = pv.shape(pv.view_for("admin"), LISTED, PAYOUT, BMU)
        self.assertEqual(set(out), {"view", "platform_prices", "payout_prices", "bmu_intelligence"})

    def test_unknown_or_missing_role_gets_the_smallest_view(self):
        for role in (None, "", "stranger"):
            self.assertEqual(pv.view_for(role), "buyer")

    def test_enum_like_and_mixed_case_roles(self):
        class R:
            value = "ADMIN"
        self.assertEqual(pv.view_for(R()), "admin")
        self.assertEqual(pv.view_for("Fisher"), "seller")

    def test_no_buyer_price_reaches_a_seller_and_no_payout_reaches_a_buyer(self):
        seller = str(pv.shape("seller", LISTED, PAYOUT, BMU))
        buyer = str(pv.shape("buyer", LISTED, PAYOUT, BMU))
        self.assertNotIn("1500", seller)
        self.assertNotIn("1100", buyer)
        self.assertNotIn("700", buyer + seller)


ANALYTICS = pathlib.Path(__file__).resolve().parents[1] / "app/api/v1/routes/analytics.py"


class AnalyticsEndpointsNeedLogin(unittest.TestCase):
    def test_every_endpoint_takes_the_logged_in_user(self):
        tree = ast.parse(ANALYTICS.read_text())
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and any(
                    isinstance(d, ast.Call) and getattr(d.func, "attr", "") == "get"
                    for d in node.decorator_list):
                names = [a.arg for a in node.args.args]
                self.assertIn("current_user", names,
                              f"{node.name} is public; every analytics endpoint needs login")

    def test_bmu_and_totals_endpoints_are_admin_only(self):
        tree = ast.parse(ANALYTICS.read_text())
        src = ANALYTICS.read_text()
        for name in ("species_summary", "monthly_trends", "platform_summary"):
            fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
            self.assertIn("_require_admin(current_user)", ast.get_source_segment(src, fn), name)


if __name__ == "__main__":
    unittest.main()
