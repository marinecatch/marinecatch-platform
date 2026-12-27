# tests/test_catch_images.py
#
# Hard-rule tests for the photo feature (image_service.py / routes/images.py).
# These are the invariants the handover note called out as non-negotiable:
# an image must never be able to publish, hide, or otherwise affect a lot's
# lot_status/visibility/is_active, and a private lot's photos must stay
# invisible to everyone but its owner and admins.
#
# Uses a throwaway file-backed SQLite DB (not :memory: — FastAPI's sync
# endpoints run in a worker thread, and SQLite's :memory: DB is private
# per-connection/thread, so TestClient requests would see an empty DB).

import os
import io
import itertools
import tempfile
import unittest

# tempfile.gettempdir() gives the right OS-specific temp folder and path
# format (Linux: /tmp/..., Windows: C:\Users\...\AppData\Local\Temp\...),
# so this file no longer assumes a Unix-style /tmp path exists.
_DB_PATH = os.path.join(tempfile.gettempdir(), "mc_test_catch_images.db")
os.environ["DATABASE_URL"] = "sqlite:///" + _DB_PATH

from app.main import app
from app.database.connection import Base, engine, SessionLocal
from app.models.user import User, UserRole
from app.models.inventory_lot import InventoryLot, OwnershipType, LotStatus
from app.core.security import create_token
import app.services.image_service as image_service

from fastapi.testclient import TestClient
from PIL import Image


class _FakeS3:
    """No real network call — just records what would have been uploaded."""
    def __init__(self):
        self.puts = {}

    def put_object(self, Bucket, Key, Body, ContentType):
        self.puts[Key] = (len(Body), ContentType)


def _jpeg_bytes(size=(100, 100), color=(10, 120, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="JPEG", quality=90)
    return buf.getvalue()


class CatchImagesTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.path.exists(_DB_PATH):
            os.remove(_DB_PATH)
        Base.metadata.create_all(bind=engine)
        cls.client = TestClient(app)
        cls.fake_s3 = _FakeS3()
        image_service._s3_client = lambda: cls.fake_s3
        image_service.settings.MEDIA_BUCKET = "test-bucket"

        db = SessionLocal()
        cls.fisher = User(name="Fisher", email="fisher@test.local", phone="+254700000101",
                           hashed_password="x", role=UserRole.FISHER)
        cls.other = User(name="Other", email="other@test.local", phone="+254700000102",
                          hashed_password="x", role=UserRole.FISHER)
        cls.admin = User(name="Admin", email="admin@test.local", phone="+254700000103",
                          hashed_password="x", role=UserRole.ADMIN)
        db.add_all([cls.fisher, cls.other, cls.admin])
        db.commit()
        for u in (cls.fisher, cls.other, cls.admin):
            db.refresh(u)
        cls.fisher_token = create_token({"user_id": cls.fisher.id})
        cls.other_token  = create_token({"user_id": cls.other.id})
        cls.admin_token  = create_token({"user_id": cls.admin.id})
        cls.db = db

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        if os.path.exists(_DB_PATH):
            os.remove(_DB_PATH)

    _lot_seq = itertools.count(1)

    def _make_lot(self, visibility="private", species="octopus"):
        lot = InventoryLot(
            lot_number=f"MC-LOT-TEST-{next(self._lot_seq):06d}",
            species=species, weight_kg=10.0, available_kg=10.0,
            source_user_id=self.fisher.id, source_name=self.fisher.name,
            landing_site="kibuyuni", ownership_type=OwnershipType.MARKETPLACE,
            selling_price_per_kg=500.0, lot_status=LotStatus.AVAILABLE,
            visibility=visibility, is_active=True,
        )
        self.db.add(lot)
        self.db.commit()
        self.db.refresh(lot)
        return lot

    def _auth(self, token):
        return {"Authorization": f"Bearer {token}"}

    def _upload(self, lot_id, token):
        return self.client.post(
            f"/api/v1/images/lots/{lot_id}",
            headers=self._auth(token),
            files={"files": ("test.jpg", _jpeg_bytes(), "image/jpeg")},
        )

    # ── Ownership ────────────────────────────────────────────────────

    def test_non_owner_cannot_upload(self):
        lot = self._make_lot()
        r = self._upload(lot.id, self.other_token)
        self.assertEqual(r.status_code, 403)

    def test_owner_can_upload(self):
        lot = self._make_lot()
        r = self._upload(lot.id, self.fisher_token)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()["images"]), 1)

    # ── Visibility: a private lot's photos are owner/admin only ─────────

    def test_private_lot_images_hidden_from_anonymous_and_strangers(self):
        lot = self._make_lot(visibility="private")
        self._upload(lot.id, self.fisher_token)

        anon = self.client.get(f"/api/v1/images/lots/{lot.id}")
        self.assertEqual(anon.status_code, 404)

        stranger = self.client.get(f"/api/v1/images/lots/{lot.id}", headers=self._auth(self.other_token))
        self.assertEqual(stranger.status_code, 404)

    def test_private_lot_images_visible_to_owner_and_admin(self):
        lot = self._make_lot(visibility="private")
        self._upload(lot.id, self.fisher_token)

        owner_view = self.client.get(f"/api/v1/images/lots/{lot.id}", headers=self._auth(self.fisher_token))
        self.assertEqual(owner_view.status_code, 200)
        self.assertEqual(len(owner_view.json()["images"]), 1)

        admin_view = self.client.get(f"/api/v1/images/lots/{lot.id}", headers=self._auth(self.admin_token))
        self.assertEqual(admin_view.status_code, 200)

    def test_public_lot_images_visible_to_anyone(self):
        lot = self._make_lot(visibility="public")
        self._upload(lot.id, self.fisher_token)
        anon = self.client.get(f"/api/v1/images/lots/{lot.id}")
        self.assertEqual(anon.status_code, 200)
        self.assertEqual(len(anon.json()["images"]), 1)

    # ── Delete: owner only until the lot goes public ────────────────────

    def test_owner_can_delete_while_lot_not_public_then_loses_that_right(self):
        lot = self._make_lot(visibility="private")
        image_id = self._upload(lot.id, self.fisher_token).json()["images"][0]["id"]

        still_private = self.client.delete(f"/api/v1/images/{image_id}", headers=self._auth(self.fisher_token))
        self.assertEqual(still_private.status_code, 200)

        image_id2 = self._upload(lot.id, self.fisher_token).json()["images"][0]["id"]
        lot.visibility = "public"
        self.db.commit()

        owner_after_public = self.client.delete(f"/api/v1/images/{image_id2}", headers=self._auth(self.fisher_token))
        self.assertEqual(owner_after_public.status_code, 403)

        admin_after_public = self.client.delete(f"/api/v1/images/{image_id2}", headers=self._auth(self.admin_token))
        self.assertEqual(admin_after_public.status_code, 200)

    # ── Verify is advisory and admin-only ───────────────────────────────

    def test_verify_is_admin_only_and_never_blocks_on_absence(self):
        lot = self._make_lot()
        image_id = self._upload(lot.id, self.fisher_token).json()["images"][0]["id"]

        owner_attempt = self.client.post(f"/api/v1/images/{image_id}/verify", headers=self._auth(self.fisher_token))
        self.assertEqual(owner_attempt.status_code, 403)

        admin_attempt = self.client.post(f"/api/v1/images/{image_id}/verify", headers=self._auth(self.admin_token))
        self.assertEqual(admin_attempt.status_code, 200)
        self.assertTrue(admin_attempt.json()["verified"])

    # ── This feature never writes publication state ─────────────────────

    def test_upload_never_changes_lot_status_or_visibility_or_is_active(self):
        lot = self._make_lot(visibility="private")
        before = (lot.lot_status, lot.visibility, lot.is_active)
        self._upload(lot.id, self.fisher_token)
        self.db.refresh(lot)
        after = (lot.lot_status, lot.visibility, lot.is_active)
        self.assertEqual(before, after)

    # ── Buyer-facing fallback order: lot photo -> catalogue -> none ─────

    def test_lot_image_payload_fallback_order(self):
        lot = self._make_lot(visibility="public", species="no_photo_species")
        payload = image_service.lot_image_payload(self.db, lot)
        self.assertEqual(payload, {"primary_image": None, "image_count": 0, "image_source": None})

        self._upload(lot.id, self.fisher_token)
        payload = image_service.lot_image_payload(self.db, lot)
        self.assertEqual(payload["image_source"], "lot")
        self.assertEqual(payload["image_count"], 1)

    # ── Species key normalization ───────────────────────────────────────

    def test_normalize_species_key(self):
        self.assertEqual(image_service.normalize_species_key("Red Squids"), "red_squids")
        self.assertEqual(image_service.normalize_species_key("  Tuna!! "), "tuna")
        self.assertEqual(image_service.normalize_species_key(None), "unknown")

    # ── Duplicate detection flags, never rejects ─────────────────────────

    def test_duplicate_photo_on_another_lot_is_flagged_not_rejected(self):
        lot_a = self._make_lot()
        lot_b = self._make_lot()
        same_bytes = _jpeg_bytes(color=(5, 5, 5))

        rec_a = image_service.process_and_store_image(
            self.db, same_bytes, lot_id=lot_a.id, uploaded_by_user_id=self.fisher.id,
        )
        rec_b = image_service.process_and_store_image(
            self.db, same_bytes, lot_id=lot_b.id, uploaded_by_user_id=self.fisher.id,
        )
        self.assertEqual(rec_a.sha256, rec_b.sha256)
        dup = image_service.find_duplicate_on_other_lot(self.db, rec_b.sha256, lot_b.id)
        self.assertEqual(dup, lot_a.id)

    # ── Rejects corrupt / oversized / wrong-type uploads ────────────────

    def test_rejects_corrupt_file(self):
        with self.assertRaises(image_service.ImageValidationError):
            image_service.process_and_store_image(
                self.db, b"not a real image", lot_id=self._make_lot().id,
                uploaded_by_user_id=self.fisher.id,
            )

    def test_rejects_oversized_file(self):
        from app.config import settings
        huge = b"\xff\xd8\xff" + b"0" * (settings.MAX_UPLOAD_MB * 1024 * 1024 + 1)
        with self.assertRaises(image_service.ImageValidationError):
            image_service.process_and_store_image(
                self.db, huge, lot_id=self._make_lot().id, uploaded_by_user_id=self.fisher.id,
            )


if __name__ == "__main__":
    unittest.main()
