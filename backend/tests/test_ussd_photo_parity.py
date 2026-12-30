# tests/test_ussd_photo_parity.py
#
# Phase 4 (USSD-to-draft photo parity): USSD itself can't carry an
# image — it's a text-only menu protocol — so parity means a USSD
# fisher's catch draft is reachable by a photo sent through a channel
# that CAN carry one (WhatsApp), without the USSD origin disadvantaging
# them in any way. This proves the plumbing end to end: create a draft
# the same way ussd_service.handle_log_catch does (channel="ussd"),
# then route a WhatsApp image message from that same fisher and check
# it lands on that draft.
#
# Uses its own isolated SQLite engine/session rather than
# app.database.connection's module-level `engine` — that global is
# created once, at whichever test file happens to import it first
# during pytest collection, bound to whatever DATABASE_URL is set at
# that exact moment, and every test file after it inherits that same
# binding regardless of its own os.environ changes (see the note in
# test_order_tracking.py for the long version). This test calls
# create_catch_draft(db=...) and route_incoming_message(db=...)
# directly rather than through TestClient/FastAPI dependency
# injection, so it can just hand them a Session from its own engine —
# no dependency override needed.

import asyncio
import io
import os
import tempfile
import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

_DB_PATH = os.path.join(tempfile.gettempdir(), "mc_test_ussd_photo_parity.db")
_engine = create_engine("sqlite:///" + _DB_PATH, connect_args={"check_same_thread": False})
_TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_engine)

from app.database.connection import Base
from app.models.user import User, UserRole
from app.models.catch_image import CatchImage
from app.core.security import hash_password
from app.services.catch_draft_service import create_catch_draft, set_asking_price
import app.api.v1.routes.whatsapp as wa_routes
import app.services.whatsapp_service as wa_service
import app.services.image_service as image_service

from PIL import Image


class _FakeS3:
    def __init__(self):
        self.puts = {}

    def put_object(self, Bucket, Key, Body, ContentType):
        self.puts[Key] = (len(Body), ContentType)


def _jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (80, 80), (20, 90, 160)).save(buf, format="JPEG", quality=85)
    return buf.getvalue()


class UssdPhotoParityTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.path.exists(_DB_PATH):
            os.remove(_DB_PATH)
        Base.metadata.create_all(bind=_engine)

        cls.fake_s3 = _FakeS3()
        image_service._s3_client = lambda: cls.fake_s3
        image_service.settings.MEDIA_BUCKET = "test-bucket"

        cls._sent = []

        async def _fake_send_text(phone, message):
            cls._sent.append((phone, message))
            return {"ok": True}

        async def _fake_download(media_id):
            return _jpeg_bytes(), "image/jpeg"

        wa_service.send_text = _fake_send_text
        wa_routes.send_text = _fake_send_text
        wa_service.download_whatsapp_media = _fake_download

        db = _TestSessionLocal()
        cls.fisher = User(
            name="USSD Fisher Parity Test", email="ussd-parity-test@example.com",
            phone="254733000111", hashed_password=hash_password("x"),
            role=UserRole.FISHER,
        )
        db.add(cls.fisher)
        db.commit()
        db.refresh(cls.fisher)
        cls.fisher_id = cls.fisher.id
        db.close()

    @classmethod
    def tearDownClass(cls):
        if os.path.exists(_DB_PATH):
            os.remove(_DB_PATH)

    def test_whatsapp_photo_attaches_to_a_ussd_created_draft(self):
        db = _TestSessionLocal()
        try:
            # Same two calls ussd_service.handle_log_catch makes at its
            # final confirmation step.
            draft = create_catch_draft(
                db=db, fisher_id=self.fisher_id, species="tuna",
                weight_kg=45.0, landing_site="kibuyuni", channel="ussd",
            )
            draft = set_asking_price(db, draft.id, 780.0)
            self.assertEqual(draft.submission_channel, "ussd")

            asyncio.run(wa_routes.route_incoming_message(
                db=db, from_phone="254733000111", text="", button_id="",
                msg_type="image", media_id="wamid.ussd-parity-test",
                msg_id="wamid.ussd-parity-test",
            ))

            images = db.query(CatchImage).filter(
                CatchImage.draft_id == draft.id
            ).all()
            self.assertEqual(len(images), 1)
            self.assertEqual(images[0].channel.value if hasattr(images[0].channel, "value") else images[0].channel, "whatsapp")
            self.assertEqual(images[0].whatsapp_message_id, "wamid.ussd-parity-test")

            # Fisher gets a confirmation reply, same as any other channel.
            self.assertTrue(any("Photo received" in msg for _, msg in self._sent))
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
