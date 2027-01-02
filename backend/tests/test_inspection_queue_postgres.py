"""
Database check of the inspection queue on a real Postgres. Skipped unless
TEST_DATABASE_URL points at an EMPTY database whose name contains "test"
(same rules as test_concurrency_postgres.py; setup runs `alembic upgrade head`).

Local Postgres with Docker, PowerShell, one line at a time:
    docker run --name mc-test-pg -e POSTGRES_PASSWORD=postgres -p 5432:5432 -d postgres:16
    docker exec mc-test-pg createdb -U postgres marinecatch_test
    $env:TEST_DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/marinecatch_test"
    python -m unittest tests.test_inspection_queue_postgres -v
"""
import os
import subprocess
import sys
import unittest
import uuid
from types import SimpleNamespace

URL = os.environ.get("TEST_DATABASE_URL", "")
SAFE = bool(URL) and "test" in URL.rsplit("/", 1)[-1].lower()


@unittest.skipUnless(SAFE, "set TEST_DATABASE_URL to an empty database with 'test' in its name")
class InspectionQueueOnPostgres(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = dict(os.environ, DATABASE_URL=URL)
        done = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"],
                              env=env, capture_output=True, text=True)
        if done.returncode != 0:
            raise unittest.SkipTest("alembic upgrade head failed:\n" + done.stderr[-800:])
        os.environ["DATABASE_URL"] = URL
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        cls.Session = sessionmaker(bind=create_engine(URL), autocommit=False, autoflush=False)

    def make_user(self, role):
        from app.models.user import User, UserRole
        tag = uuid.uuid4().hex[:8]
        user = User(name=f"Queue {role}", email=f"{tag}@example.test",
                    phone=f"2547{tag[:8]}"[:12], hashed_password="x", role=UserRole(role))
        self.db.add(user)
        self.db.commit()
        return user

    def setUp(self):
        self.db = self.Session()
        self.user = self.make_user("fisher")

    def tearDown(self):
        self.db.close()

    def lot(self, ownership="marketplace", visibility=None, kg=20.0, user=None):
        from app.models.inventory_lot import InventoryLot, OwnershipType
        from app.services.listing_rules import initial_visibility
        tag = uuid.uuid4().hex[:8]
        user = user or self.user
        lot = InventoryLot(
            lot_number=f"Q-{tag}", species="Tuna", weight_kg=kg, available_kg=kg,
            source_user_id=user.id, source_name="Queue Test", landing_site="Test",
            selling_price_per_kg=1000, ownership_type=OwnershipType(ownership),
            visibility=visibility or initial_visibility(ownership))
        self.db.add(lot)
        self.db.commit()
        return lot.id

    def inspect(self, lot_id):
        from app.models.quality_inspection import QualityInspection
        self.db.add(QualityInspection(lot_id=lot_id, status="passed", grade="A"))
        self.db.commit()

    def queue(self):
        from app.api.v1.routes.compliance import pending_inspections
        out = pending_inspections(current_user=SimpleNamespace(role="admin"), db=self.db)
        return ({r["lot_id"] for r in out["pending"]},
                {r["lot_id"] for r in out["live_without_inspection"]})

    def test_new_fisher_or_admin_listing_is_in_the_queue(self):
        lot_id = self.lot("marketplace")
        pending, _ = self.queue()
        self.assertIn(lot_id, pending)

    def test_consignment_listing_is_in_the_queue(self):
        lot_id = self.lot("consignment")
        pending, _ = self.queue()
        self.assertIn(lot_id, pending)

    def test_draft_inspection_with_no_lot_does_not_empty_the_queue(self):
        # the regression: an inspection row with lot_id NULL (a catch draft)
        from app.models.quality_inspection import QualityInspection
        lot_id = self.lot("marketplace")
        self.db.add(QualityInspection(lot_id=None, status="passed", grade="A"))
        self.db.commit()
        pending, _ = self.queue()
        self.assertIn(lot_id, pending)

    def test_draft_only_inspection_keeps_supplier_and_admin_lots_in_the_queue(self):
        # Only a draft inspection (lot_id NULL) exists. Newly logged supplier
        # and admin lots must still be listed, and the fisher lot too.
        from app.models.quality_inspection import QualityInspection
        self.db.add(QualityInspection(lot_id=None, status="passed", grade="B"))
        self.db.commit()
        supplier = self.make_user("supplier")
        admin = self.make_user("admin")
        from_fisher = self.lot("marketplace")
        from_supplier = self.lot("consignment", user=supplier)
        logged_by_admin = self.lot("marketplace", user=admin)
        pending, live = self.queue()
        for lot_id in (from_fisher, from_supplier, logged_by_admin):
            self.assertIn(lot_id, pending)
            self.assertNotIn(lot_id, live)

    def test_two_draft_inspections_do_not_break_it_either(self):
        from app.models.quality_inspection import QualityInspection
        for _ in range(2):
            self.db.add(QualityInspection(lot_id=None, status="passed", grade="A"))
        self.db.commit()
        lot_id = self.lot("marketplace")
        pending, _ = self.queue()
        self.assertIn(lot_id, pending)

    def test_inspected_lot_leaves_the_queue(self):
        lot_id = self.lot("marketplace")
        self.inspect(lot_id)
        pending, live = self.queue()
        self.assertNotIn(lot_id, pending)
        self.assertNotIn(lot_id, live)

    def test_owned_stock_is_not_queued(self):
        lot_id = self.lot("marinecatch_owned")
        pending, live = self.queue()
        self.assertNotIn(lot_id, pending)
        self.assertNotIn(lot_id, live)

    def test_live_uninspected_fisher_lot_is_flagged(self):
        lot_id = self.lot("marketplace", visibility="public")
        pending, live = self.queue()
        self.assertNotIn(lot_id, pending)
        self.assertIn(lot_id, live)

    def test_empty_lot_is_not_queued(self):
        lot_id = self.lot("marketplace", kg=0.0)
        pending, _ = self.queue()
        self.assertNotIn(lot_id, pending)


if __name__ == "__main__":
    unittest.main()
