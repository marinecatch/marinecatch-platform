# app/services/image_service.py
#
# WHY THIS FILE EXISTS:
# One code path for validating, resizing and storing a photo —
# used by the HTML/React upload endpoints (routes/images.py) today,
# and by the WhatsApp media pipeline later (Phase 3). Backend-
# controlled upload, not presigned direct-to-S3, so every channel
# gets the same validation and derivatives.
#
# HARD RULES (each needs a test — see handover note section 4):
# 1. This file never writes lot_status, visibility or is_active.
#    It doesn't even import those enums.
# 2. Public exposure of a lot's images is decided by the caller
#    (routes/images.py, routes/inventory.py), not here.
# 3. An image is advisory until an admin sets verified_at — that
#    never gates publication.

import hashlib
import io
import re
import uuid
from datetime import datetime, timezone
from typing import Optional, Tuple

from PIL import Image
from sqlalchemy.orm import Session

from app.config import settings
from app.models.catch_image import (
    CatchImage, ImageKind, ImageChannel, ImageStatus, SpeciesCatalogImage,
)

MEDIUM_MAX_PX = 1200
THUMB_MAX_PX  = 320
JPEG_QUALITY  = 82


class ImageValidationError(ValueError):
    """Raised for anything the caller should turn into a 400, not a 500."""
    pass


# ── SPECIES KEY NORMALIZATION ───────────────────────────────────────
# InventoryLot.species is free text (not a foreign key — four separate
# channels normalize it their own way today: the USSD SPECIES_MAP, two
# lists in whatsapp.py, and client JS in the fisher portal). This gives
# the catalogue a single, consistent lookup key without touching any
# of those four places. Reuses the same keys already in SPECIES_MAP
# (tuna, sea_cucumber, ...).

def normalize_species_key(species: Optional[str]) -> str:
    key = (species or "").strip().lower()
    key = re.sub(r"[^a-z0-9]+", "_", key)
    key = re.sub(r"_+", "_", key).strip("_")
    return key or "unknown"


# ── S3 CLIENT ────────────────────────────────────────────────────────

def _s3_client():
    import boto3
    from botocore.config import Config as BotoConfig
    kwargs = {
        "region_name": settings.AWS_REGION,
        "config": BotoConfig(retries={"max_attempts": 3, "mode": "standard"}),
    }
    # MEDIA_S3_ENDPOINT_URL set => an S3-compatible provider (Cloudflare
    # R2, etc.) rather than real AWS S3. Credentials are passed explicitly
    # here (not left to boto3's default chain) so this one bucket's keys
    # never collide with any other AWS credentials this process might see.
    if settings.MEDIA_S3_ENDPOINT_URL:
        kwargs["endpoint_url"] = settings.MEDIA_S3_ENDPOINT_URL
        kwargs["aws_access_key_id"] = settings.MEDIA_S3_ACCESS_KEY_ID
        kwargs["aws_secret_access_key"] = settings.MEDIA_S3_SECRET_ACCESS_KEY
    return boto3.client("s3", **kwargs)


def build_url(storage_key: Optional[str]) -> Optional[str]:
    if not storage_key or not settings.MEDIA_CDN_BASE_URL:
        return None
    return f"{settings.MEDIA_CDN_BASE_URL.rstrip('/')}/{storage_key}"


# ── VALIDATION ───────────────────────────────────────────────────────

def _sniff_mime(data: bytes) -> str:
    """Trust magic bytes, never the client's Content-Type header."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    raise ImageValidationError(
        "Unsupported file type — only JPEG, PNG and WebP photos are accepted"
    )


def _load_and_verify(data: bytes) -> Image.Image:
    """
    Rejects a corrupt file or a polyglot pretending to be an image.
    Re-encoding on save (see _resize_strip) is the second line of
    defense — nothing we store as a derivative is a passthrough of
    the uploaded bytes.
    """
    try:
        probe = Image.open(io.BytesIO(data))
        probe.verify()
    except Exception:
        raise ImageValidationError("Could not read this as a valid image file")
    try:
        img = Image.open(io.BytesIO(data))  # verify() exhausts the first handle
        img.load()
    except Exception:
        raise ImageValidationError("Could not read this as a valid image file")
    return img


def _extract_exif(img: Image.Image) -> Tuple[Optional[datetime], Optional[str]]:
    """
    Best-effort only — never raises. GPS is returned as "lat,lon" for
    admin-only display; it is never written to a public derivative.
    """
    taken_at, gps_str = None, None
    try:
        exif = img.getexif()
        if exif:
            exif_ifd = exif.get_ifd(0x8769) or {}
            raw_dt = exif_ifd.get(36867) or exif_ifd.get(36868) or exif.get(306)
            if raw_dt:
                try:
                    taken_at = datetime.strptime(
                        raw_dt, "%Y:%m:%d %H:%M:%S"
                    ).replace(tzinfo=timezone.utc)
                except Exception:
                    taken_at = None

            gps_ifd = exif.get_ifd(0x8825) or {}
            lat = _dms_to_deg(gps_ifd.get(2), gps_ifd.get(1))
            lon = _dms_to_deg(gps_ifd.get(4), gps_ifd.get(3))
            if lat is not None and lon is not None:
                gps_str = f"{lat:.6f},{lon:.6f}"
    except Exception:
        pass
    return taken_at, gps_str


def _dms_to_deg(dms, ref) -> Optional[float]:
    if not dms or not ref:
        return None
    try:
        d, m, s = dms
        deg = float(d) + float(m) / 60.0 + float(s) / 3600.0
        if ref in ("S", "W"):
            deg = -deg
        return deg
    except Exception:
        return None


def _resize_strip(img: Image.Image, max_px: int) -> bytes:
    """
    Downscales and re-encodes as JPEG. Pillow's .save() with no exif=
    kwarg omits all metadata — this is how GPS is stripped from the
    public derivatives while staying in the exif_taken_at/exif_gps
    columns for admins.
    """
    im = img.convert("RGB") if img.mode not in ("RGB", "L") else img.copy()
    im = im.copy()
    im.thumbnail((max_px, max_px), Image.LANCZOS)
    buf = io.BytesIO()
    im.convert("RGB").save(buf, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    return buf.getvalue()


# ── DUPLICATE DETECTION ───────────────────────────────────────────────

def find_duplicate_on_other_lot(
    db: Session, sha256: str, lot_id: Optional[int]
) -> Optional[int]:
    """Flag for admin review — never reject. Legitimate re-uploads happen."""
    q = db.query(CatchImage.lot_id).filter(
        CatchImage.sha256 == sha256,
        CatchImage.status == ImageStatus.ACTIVE.value,
        CatchImage.lot_id.isnot(None),
    )
    if lot_id:
        q = q.filter(CatchImage.lot_id != lot_id)
    row = q.first()
    return row[0] if row else None


# ── PRIMARY / ORDERING HELPERS ────────────────────────────────────────

def _owner_filter(draft_id, lot_id):
    if lot_id:
        return [CatchImage.lot_id == lot_id]
    if draft_id:
        return [CatchImage.draft_id == draft_id]
    return []


def _next_sort_order(db: Session, draft_id, lot_id) -> int:
    flt = _owner_filter(draft_id, lot_id)
    if not flt:
        return 0
    return db.query(CatchImage).filter(*flt).count()


def _ensure_primary(db: Session, record: CatchImage) -> None:
    flt = _owner_filter(record.draft_id, record.lot_id)
    if not flt:
        return
    has_primary = db.query(CatchImage).filter(
        *flt, CatchImage.is_primary == True, CatchImage.status == ImageStatus.ACTIVE.value
    ).first()
    if not has_primary:
        record.is_primary = True


def set_primary(db: Session, image: CatchImage) -> None:
    flt = _owner_filter(image.draft_id, image.lot_id)
    if flt:
        db.query(CatchImage).filter(*flt).update({CatchImage.is_primary: False})
    image.is_primary = True
    db.commit()


# ── CORE: VALIDATE, RESIZE, STORE ─────────────────────────────────────

def process_and_store_image(
    db: Session,
    data: bytes,
    *,
    draft_id: Optional[int] = None,
    lot_id: Optional[int] = None,
    inspection_id: Optional[int] = None,
    kind: str = ImageKind.CATCH.value,
    uploaded_by_user_id: Optional[int] = None,
    channel: Optional[str] = None,
    whatsapp_message_id: Optional[str] = None,
) -> CatchImage:
    if not any([draft_id, lot_id, inspection_id]):
        raise ImageValidationError(
            "An image must be attached to a draft, a lot or an inspection"
        )
    if not settings.MEDIA_BUCKET:
        raise ImageValidationError(
            "Media storage is not configured yet (MEDIA_BUCKET is unset)"
        )

    if len(data) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise ImageValidationError(f"File exceeds the {settings.MAX_UPLOAD_MB}MB limit")

    # Idempotency: a WhatsApp webhook retry with the same message id is a no-op.
    if whatsapp_message_id:
        existing = db.query(CatchImage).filter(
            CatchImage.whatsapp_message_id == whatsapp_message_id
        ).first()
        if existing:
            return existing

    mime = _sniff_mime(data)
    sha256 = hashlib.sha256(data).hexdigest()
    img = _load_and_verify(data)
    taken_at, gps = _extract_exif(img)
    width, height = img.size

    image_uuid = str(uuid.uuid4())
    prefix = f"catch/{image_uuid}"
    orig_key   = f"{prefix}/orig.jpg"
    medium_key = f"{prefix}/medium.jpg"
    thumb_key  = f"{prefix}/thumb.jpg"

    medium_bytes = _resize_strip(img, MEDIUM_MAX_PX)
    thumb_bytes  = _resize_strip(img, THUMB_MAX_PX)

    s3 = _s3_client()
    # Original kept private (admin presigned access only) — never served
    # through CloudFront. Validated+verified above, but not re-encoded,
    # so field agents and inspectors can still see full resolution/EXIF.
    s3.put_object(Bucket=settings.MEDIA_BUCKET, Key=orig_key, Body=data, ContentType=mime)
    s3.put_object(Bucket=settings.MEDIA_BUCKET, Key=medium_key, Body=medium_bytes, ContentType="image/jpeg")
    s3.put_object(Bucket=settings.MEDIA_BUCKET, Key=thumb_key, Body=thumb_bytes, ContentType="image/jpeg")

    record = CatchImage(
        image_uuid=image_uuid,
        draft_id=draft_id, lot_id=lot_id, inspection_id=inspection_id,
        kind=kind,
        storage_key_original=orig_key,
        storage_key_medium=medium_key,
        storage_key_thumb=thumb_key,
        mime_type=mime, bytes=len(data), width=width, height=height, sha256=sha256,
        exif_taken_at=taken_at, exif_gps=gps,
        uploaded_by_user_id=uploaded_by_user_id, channel=channel,
        whatsapp_message_id=whatsapp_message_id,
        is_primary=False,
        sort_order=_next_sort_order(db, draft_id, lot_id),
        status=ImageStatus.ACTIVE.value,
    )
    db.add(record)
    db.flush()
    _ensure_primary(db, record)
    db.commit()
    db.refresh(record)
    return record


def soft_delete_image(db: Session, image: CatchImage) -> None:
    """
    Storage objects are removed by a cleanup job, not inline here —
    keeps this request fast and avoids losing the object if the DB
    commit fails after a successful delete call.
    """
    image.status = ImageStatus.REMOVED.value
    db.commit()


def verify_image(db: Session, image: CatchImage, verified_by_user_id: int) -> None:
    """Confirms the photo matches the lot. Never affects publication."""
    image.verified_by_user_id = verified_by_user_id
    image.verified_at = datetime.now(timezone.utc)
    db.commit()


# ── SERIALIZATION ──────────────────────────────────────────────────────

def image_payload(image: CatchImage) -> dict:
    return {
        "id": image.image_uuid,
        "kind": getattr(image.kind, "value", image.kind),
        "thumb_url": build_url(image.storage_key_thumb),
        "medium_url": build_url(image.storage_key_medium),
        "is_primary": image.is_primary,
        "sort_order": image.sort_order,
        "status": getattr(image.status, "value", image.status),
        "verified": image.verified_at is not None,
        "created_at": image.created_at,
    }


def lot_image_payload(db: Session, lot) -> dict:
    """
    Buyer-facing resolution order: the lot's own primary active image,
    else first by sort_order, else the species catalogue image, else
    nothing (client shows its own placeholder).
    """
    images = (
        db.query(CatchImage)
        .filter(CatchImage.lot_id == lot.id, CatchImage.status == ImageStatus.ACTIVE.value)
        .order_by(CatchImage.is_primary.desc(), CatchImage.sort_order.asc())
        .all()
    )
    if images:
        primary = images[0]
        return {
            "primary_image": {
                "thumb_url": build_url(primary.storage_key_thumb),
                "medium_url": build_url(primary.storage_key_medium),
                "source": "lot",
                "verified": primary.verified_at is not None,
            },
            "image_count": len(images),
            "image_source": "lot",
        }

    key = normalize_species_key(lot.species)
    catalogue = (
        db.query(SpeciesCatalogImage)
        .filter(SpeciesCatalogImage.species_key == key, SpeciesCatalogImage.is_active == True)
        .order_by(SpeciesCatalogImage.is_primary.desc(), SpeciesCatalogImage.sort_order.asc())
        .first()
    )
    if catalogue:
        return {
            "primary_image": {
                "thumb_url": build_url(catalogue.storage_key),
                "medium_url": build_url(catalogue.storage_key),
                "source": "catalogue",
                "verified": False,
            },
            "image_count": 0,
            "image_source": "catalogue",
        }

    return {"primary_image": None, "image_count": 0, "image_source": None}
