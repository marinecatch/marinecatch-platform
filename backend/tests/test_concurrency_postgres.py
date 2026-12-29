"""
Database-backed checks that the pure tests cannot make: row locks and unique
constraints on a real Postgres. Skipped unless TEST_DATABASE_URL points at an
EMPTY database whose name contains "test". Never point it at a real database:
the tests create their own rows and the setup runs `alembic upgrade head`.

PowerShell, from the backend folder (needs a local Postgres):
    $env:TEST_DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/marinecatch_test"
    python -m unittest tests.test_concurrency_postgres -v
"""
import os
import subprocess
import sys
import threading
import unittest
import uuid

URL = os.environ.get("TEST_DATABASE_URL", "")
SAFE = bool(URL) and "test" in URL.rsplit("/", 1)[-1].lower()


@unittest.skipUnless(SAFE, "set TEST_DATABASE_URL to an empty database with 'test' in its name")
class PostgresChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = dict(os.environ, DATABASE_URL=URL)
        done = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"],
                              env=env, capture_output=True, text=True)
        if done.returncode != 0:
            raise unittest.SkipTest("alembic upgrade head failed on the test database:\n"
                                    + done.stderr[-800:])
        os.environ["DATABASE_URL"] = URL
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        cls.engine = create_engine(URL)
        cls.Session = sessionmaker(bind=cls.engine, autocommit=False, autoflush=False)

    def make_lot(self, kg):
        from app.models.user import User
        from app.models.inventory_lot import InventoryLot
        tag = uuid.uuid4().hex[:8]
        db = self.Session()
        try:
            user = User(name="Test Fisher", email=f"{tag}@example.test",
                        phone=f"2547{tag[:8]}"[:12], hashed_password="x")
            db.add(user)
            db.flush()
            lot = InventoryLot(lot_number=f"T-{tag}", species="Tuna", weight_kg=kg,
                               available_kg=kg, source_user_id=user.id, source_name="Test",
                               landing_site="Test", selling_price_per_kg=1000)
            db.add(lot)
            db.commit()
            return lot.id
        finally:
            db.close()

    def test_two_buyers_cannot_oversell_one_lot(self):
        from fastapi import HTTPException
        from app.services.inventory_service import reserve_stock
        lot_id = self.make_lot(10.0)
        barrier = threading.Barrier(2)
        results = []

        def buyer():
            db = self.Session()
            try:
                barrier.wait()
                reserve_stock(db, lot_id, 8.0)
                db.commit()
                results.append("ok")
            except HTTPException:
                db.rollback()
                results.append("refused")
            finally:
                db.close()

        threads = [threading.Thread(target=buyer) for _ in range(2)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sorted(results), ["ok", "refused"])

        from app.models.inventory_lot import InventoryLot
        db = self.Session()
        lot = db.query(InventoryLot).filter(InventoryLot.id == lot_id).first()
        self.assertEqual((lot.reserved_kg, lot.available_kg), (8.0, 2.0))
        db.close()

    def test_same_mpesa_receipt_cannot_be_stored_twice(self):
        from sqlalchemy.exc import IntegrityError
        from app.models.mpesa_callback import MpesaCallback
        receipt = "T" + uuid.uuid4().hex[:9].upper()
        db = self.Session()
        db.add(MpesaCallback(checkout_request_id="ws_CO_1", receipt=receipt,
                             outcome="applied", result_code=0))
        db.commit()
        db.add(MpesaCallback(checkout_request_id="ws_CO_1", receipt=receipt,
                             outcome="applied", result_code=0))
        with self.assertRaises(IntegrityError):
            db.commit()
        db.rollback()
        db.close()


if __name__ == "__main__":
    unittest.main()
