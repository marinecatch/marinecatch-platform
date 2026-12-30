# tests/test_order_tracking.py
#
# Tests for the public GET /orders/track/{order_id} endpoint: the
# phone-number verification, the uniform not-found/mismatch response,
# and the rate limit that stops phone-guessing and order_id enumeration.
#
# Uses its own SQLite engine + a FastAPI dependency override for get_db,
# rather than relying on app.database.connection's module-level engine:
# that global engine is created once, at whichever test module first
# imports app.database.connection, bound to whatever DATABASE_URL is
# set at that exact moment — since pytest imports every test module
# during collection, the file that happens to be collected first
# "wins" that race for every test file after it, regardless of what
# they set os.environ to themselves (test_catch_images.py currently
# wins it, being first alphabetically). Building an isolated engine
# here and overriding the dependency sidesteps that race entirely.

import io
import os
import tempfile
import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

_DB_PATH = os.path.join(tempfile.gettempdir(), "mc_test_order_tracking.db")

from app.main import app
from app.database.connection import Base, get_db
from app.models.user import User, UserRole
from app.models.order import Order, OrderStatus, OrderType
from app.core.security import hash_password

_engine = create_engine(
    "sqlite:///" + _DB_PATH,
    connect_args={"check_same_thread": False},
)
_TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_engine)


def _override_get_db():
    db = _TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


class OrderTrackingTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.path.exists(_DB_PATH):
            os.remove(_DB_PATH)
        Base.metadata.create_all(bind=_engine)
        app.dependency_overrides[get_db] = _override_get_db
        cls.client = TestClient(app)

        db = _TestSessionLocal()
        buyer = User(
            name="Neptune Hotels", email="neptune-tracking-test@example.com",
            phone="254712345678", hashed_password=hash_password("x"),
            role=UserRole.BUYER,
        )
        db.add(buyer)
        db.commit()
        db.refresh(buyer)

        order = Order(
            buyer_id=buyer.id, order_type=OrderType.MARKETPLACE,
            species="Red Snapper", quantity_kg=10.0, price_per_kg=500.0,
            total_kes=5000.0, platform_fee_kes=0.0, net_to_fisher_kes=5000.0,
            commission_rate="0", status=OrderStatus.CONFIRMED,
            delivery_address="Diani Beach Road",
        )
        db.add(order)
        db.commit()
        db.refresh(order)

        cls.buyer_id = buyer.id
        cls.order_id = order.id
        db.close()

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.pop(get_db, None)
        if os.path.exists(_DB_PATH):
            os.remove(_DB_PATH)

    def _track(self, order_id, phone, ip="1.1.1.1"):
        # Each test uses its own fake source IP (via X-Forwarded-For,
        # which _client_ip checks first) so the per-IP rate limit from
        # one test doesn't bleed into the next — they share one DB
        # across the whole class, same as the attempts table would
        # across requests in production.
        return self.client.get(
            f"/api/v1/orders/track/{order_id}",
            params={"phone": phone},
            headers={"X-Forwarded-For": ip},
        )

    # ── correctness ──────────────────────────────────────────────

    def test_correct_phone_any_reasonable_format_succeeds(self):
        for i, fmt in enumerate(("254712345678", "+254712345678", "0712345678", "0712 345 678")):
            resp = self._track(self.order_id, fmt, ip=f"10.0.0.{i}")
            self.assertEqual(resp.status_code, 200, fmt)
            body = resp.json()
            self.assertEqual(body["order_id"], self.order_id)
            self.assertEqual(body["delivery_address"], "Diani Beach Road")

    def test_wrong_phone_is_generic_404(self):
        resp = self._track(self.order_id, "254700000000", ip="10.0.1.1")
        self.assertEqual(resp.status_code, 404)

    def test_nonexistent_order_is_the_same_generic_404(self):
        # Same status AND same body as a wrong phone on a real order —
        # that's what stops the 404-vs-403 oracle from before.
        missing_resp = self._track(999999, "254700000000", ip="10.0.2.1")
        wrong_phone_resp = self._track(self.order_id, "254700000000", ip="10.0.2.2")
        self.assertEqual(missing_resp.status_code, 404)
        self.assertEqual(missing_resp.json(), wrong_phone_resp.json())

    def test_partial_or_substring_number_does_not_match(self):
        # Old code did `phone[-9:] in buyer.phone` (substring check) —
        # make sure the fixed exact-match logic rejects a near-miss.
        resp = self._track(self.order_id, "254712345600", ip="10.0.3.1")  # last 9 differ
        self.assertEqual(resp.status_code, 404)

    # ── rate limiting ────────────────────────────────────────────

    def test_repeated_wrong_guesses_on_one_order_get_locked_out(self):
        order_id = self.order_id
        last = None
        for _ in range(10):
            last = self._track(order_id, "254799999999", ip="10.0.4.1")
        self.assertEqual(last.status_code, 429)

    def test_enumerating_order_ids_gets_locked_out_per_ip(self):
        last = None
        for oid in range(800000, 800030):
            last = self._track(oid, "254711111111", ip="10.0.5.1")
        self.assertEqual(last.status_code, 429)

    def test_different_ips_are_not_affected_by_each_others_lockout(self):
        # Burn out one IP's budget...
        for _ in range(10):
            self._track(self.order_id, "254799999999", ip="10.0.6.1")
        # ...a different IP making a correct request is unaffected.
        resp = self._track(self.order_id, "254712345678", ip="10.0.6.2")
        self.assertEqual(resp.status_code, 200)


if __name__ == "__main__":
    unittest.main()
