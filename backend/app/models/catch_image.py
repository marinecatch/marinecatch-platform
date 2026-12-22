# app/models/catch_image.py
#
# WHY THIS FILE EXISTS:
# Real photos of a catch, lot or inspection, plus a central
# species catalogue image used as a fallback when no real photo
# exists yet.
#
# This file (and this file alone) is responsible for photo storage
# metadata. It never writes lot_status, visibility or is_active —
# publishing stays entirely the job of compliance/inventory.
#
# Continuity: a draft's images carry draft_id. When the draft is
# accepted and becomes a lot, accept_draft_and_create_lot sets
# lot_id on those same rows (keeping draft_id for provenance) —
# the photos are never copied.

from sqlalchemy import (
    Column, Integer, String, Float, Boolean,
    DateTime, ForeignKey, Text, BigInteger, Enum as SAEnum
)
from sqlalchemy.sql import func
from app.database.connection import Base
import enum
import uuid


class ImageKind(str, enum.Enum):
    CATCH      = "catch"       # Photo of the catch/lot itself
    INSPECTION = "inspection"  # Taken by an inspector during grading
    CUSTODY    = "custody"     # Taken at a handover/custody event


class ImageChannel(str, enum.Enum):
    WEB_FISHER = "web_fisher"
    WEB_ADMIN  = "web_admin"
    WHATSAPP   = "whatsapp"
    FIELD_AGENT = "field_agent"


class ImageStatus(str, enum.Enum):
    ACTIVE  = "active"
    REMOVED = "removed"   # Soft delete; storage object removed by a job
    REJECTED = "rejected" # Failed validation/moderation


class CatchImage(Base):
    __tablename__ = "catch_images"

    id          = Column(Integer, primary_key=True, index=True)
    image_uuid  = Column(String(36), unique=True, nullable=False, index=True,
                         default=lambda: str(uuid.uuid4()))
    # Unguessable public identifier — never expose the integer id in URLs.

    # ── OWNER (at least one must be set) ──────────────────────────
    draft_id       = Column(Integer, ForeignKey("catch_drafts.id"), nullable=True, index=True)
    lot_id         = Column(Integer, ForeignKey("inventory_lots.id"), nullable=True, index=True)
    inspection_id  = Column(Integer, ForeignKey("quality_inspections.id"), nullable=True, index=True)

    kind = Column(
        SAEnum(ImageKind, name="imagekind", create_type=True,
               values_callable=lambda x: [e.value for e in x]),
        default=ImageKind.CATCH, nullable=False
    )

    # ── STORAGE ────────────────────────────────────────────────────
    storage_key_original = Column(String(500), nullable=False)
    storage_key_medium    = Column(String(500), nullable=True)
    storage_key_thumb      = Column(String(500), nullable=True)

    mime_type   = Column(String(50), nullable=False)
    bytes       = Column(BigInteger, nullable=True)
    width       = Column(Integer, nullable=True)
    height      = Column(Integer, nullable=True)
    sha256      = Column(String(64), nullable=True, index=True)
    # Used for duplicate detection across lots — flagged, not rejected.

    exif_taken_at = Column(DateTime(timezone=True), nullable=True)
    exif_gps      = Column(String(100), nullable=True)
    # Metadata only, admin-visible. Stripped from the public derivatives.

    # ── PROVENANCE ─────────────────────────────────────────────────
    uploaded_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    channel = Column(
        SAEnum(ImageChannel, name="imagechannel", create_type=True,
               values_callable=lambda x: [e.value for e in x]),
        nullable=True
    )
    whatsapp_message_id = Column(String(100), nullable=True, unique=True)
    # Idempotency key for WhatsApp media retries.

    # ── DISPLAY ──────────────────────────────────────────────────
    is_primary  = Column(Boolean, default=False, nullable=False)
    sort_order  = Column(Integer, default=0, nullable=False)

    status = Column(
        SAEnum(ImageStatus, name="imagestatus", create_type=True,
               values_callable=lambda x: [e.value for e in x]),
        default=ImageStatus.ACTIVE, nullable=False, index=True
    )

    # ── VERIFICATION (does not affect publication) ────────────────
    verified_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    verified_at          = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<CatchImage {self.image_uuid} kind={self.kind} lot_id={self.lot_id}>"


class SpeciesCatalogImage(Base):
    """
    Central, per-species reference image — used as the buyer-facing
    fallback when a lot has no real photo yet. Original photography
    only (no scraped stock), per compliance risk around species
    misidentification.
    """
    __tablename__ = "species_catalog_images"

    id           = Column(Integer, primary_key=True, index=True)
    species_key  = Column(String(50), nullable=False, index=True)
    # Normalized key — see normalize_species_key() in image_service.py.
    # Free text on InventoryLot.species means this is a lookup key,
    # not a foreign key relationship to it.

    species_id   = Column(Integer, ForeignKey("species.id"), nullable=True)
    # Soft link to the species registry, where a match exists.

    storage_key  = Column(String(500), nullable=False)
    alt_text     = Column(String(200), nullable=True)
    credit       = Column(String(200), nullable=True)
    license      = Column(String(100), nullable=True)

    is_primary   = Column(Boolean, default=True, nullable=False)
    sort_order   = Column(Integer, default=0, nullable=False)
    is_active    = Column(Boolean, default=True, nullable=False)

    created_at   = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<SpeciesCatalogImage {self.species_key}>"
