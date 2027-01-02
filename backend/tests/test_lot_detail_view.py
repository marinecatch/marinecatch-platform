"""The public lot-detail endpoint must not leak internal pricing or fees."""
import pathlib
import unittest

from app.services import lot_detail_view as v

ROOT = pathlib.Path(__file__).resolve().parents[2]
FULL = {"id": 1, "species": "tuna", "selling_price_per_kg": 900,
        "min_price_per_kg": 700, "reserved_kg": 3, "iuu_risk_flag": False,
        "handling_fee_kes": 50, "qa_fee_kes": 20,
        "cold_storage_fee_per_kg_per_day": 2, "logistics_responsibility": "buyer",
        "batch_number": "B1", "grade": "A"}


class Shape(unittest.TestCase):
    def test_anonymous_and_buyer_lose_internal_fields(self):
        for role in (None, "buyer", "fisher", "supplier"):
            out = v.shape(FULL, role)
            for f in v.INTERNAL_FIELDS:
                self.assertNotIn(f, out, f"{f} leaked to {role}")
            self.assertEqual(out["selling_price_per_kg"], 900)
            self.assertEqual(out["grade"], "A")

    def test_admin_sees_everything(self):
        self.assertEqual(v.shape(FULL, "admin"), FULL)

    def test_enum_role_admin(self):
        class R:  # mimics UserRole.ADMIN
            value = "admin"
        self.assertTrue(v.is_admin(R()))

    def test_only_public_lots_for_non_admin(self):
        self.assertTrue(v.can_view(None, "public"))
        self.assertFalse(v.can_view(None, "private"))
        self.assertFalse(v.can_view("buyer", "partner_only"))
        self.assertTrue(v.can_view("admin", "private"))

    def test_route_is_wired(self):
        src = (ROOT / "backend/app/api/v1/routes/inventory.py").read_text()
        i = src.index("def get_lot(")
        body = src[i:i + 1400]
        self.assertIn("get_optional_user", body)
        self.assertIn("lot_detail_view.shape", src[i:i + 4500])


if __name__ == "__main__":
    unittest.main()
