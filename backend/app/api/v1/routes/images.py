# app/api/v1/routes/images.py
#
# WHY THIS FILE EXISTS:
# Upload/list/manage photos for a catch draft or inventory lot, plus
# the admin-managed species catalogue (fallback image when a lot has
# no real photo yet).
#
# HARD RULES — see app/services/image_service.py's module docstring.
# This router never imports LotStatus / sets lot.visibility / is_active.
# Publication stays entirely the job of routes/compliance.py and the
# PATCH /inventory/{id} endpoint.

from typing import List, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.api.v1.routes.users import get_current_user
from app.core.security import decode_token
from app.services.user_service import get_user_by_id
from app.services import image_service
from app.services.image_service import ImageValidationError
from app.models.catch_image import CatchImage, ImageStatus, ImageKind, SpeciesCatalogImage
from app.models.catch_draft import CatchDraft
from app.models.inventory_lot import InventoryLot, LotStatus
from app.models.quality_inspection import QualityInspection

router = APIRouter(prefix="/images", tags=["Images"])

_security_optional = HTTPBearer(auto_error=False)


def get_current_user_optional(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_security_optional),
    db: Session = Depends(get_db),
):
    """
    Same as get_current_user, but returns None instead of 401 when no
    (or an invalid) token is supplied — GET /images/lots/{id} is public,
    same as GET /inventory, but shows more to the owner/admin.
    """
    if not credentials:
        return None
    payload = decode_token(credentials.credentials)
    if not payload:
        return None
    return get_user_by_id(db, payload.get("user_id"))


def _is_admin(user) -> bool:
    return bool(user) and str(getattr(user, "role", "")).lower() in ("admin", "userrole.admin")


def _lot_is_public(lot: InventoryLot) -> bool:
    own = getattr(lot.ownership_type, "value", lot.ownership_type)
    status_val = getattr(lot.lot_status, "value", lot.lot_status)
    return (
        status_val in (LotStatus.AVAILABLE.value, LotStatus.PARTIALLY_SOLD.value)
        and lot.is_active
        and lot.available_kg > 0
        and lot.visibility != "private"
    ) or own in ("marinecatch_owned", "contract_reserved")


def _get_lot_or_404(db: Session, lot_id: int) -> InventoryLot:
    lot = db.query(InventoryLot).filter(InventoryLot.id == lot_id).first()
    if not lot:
        raise HTTPException(status_code=404, detail="Lot not found")
    return lot


def _get_draft_or_404(db: Session, draft_id: int) -> CatchDraft:
    draft = db.query(CatchDraft).filter(CatchDraft.id == draft_id).first()
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")
    return draft


async def _read_upload(file: UploadFile) -> bytes:
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail=f"{file.filename}: empty file")
    return data


# ── UPLOAD ───────────────────────────────────────────────────────────

@router.post("/lots/{lot_id}")
async def upload_lot_images(
    lot_id: int,
    files: List[UploadFile] = File(...),
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lot = _get_lot_or_404(db, lot_id)
    if lot.source_user_id != current_user.id and not _is_admin(current_user):
        raise HTTPException(status_code=403, detail="Only the lot owner or an admin can add photos")

    created = []
    for f in files:
        data = await _read_upload(f)
        try:
            record = image_service.process_and_store_image(
                db, data,
                lot_id=lot.id,
                kind=ImageKind.CATCH.value,
                uploaded_by_user_id=current_user.id,
                channel="web_admin" if _is_admin(current_user) else "web_fisher",
            )
        except ImageValidationError as e:
            raise HTTPException(status_code=400, detail=f"{f.filename}: {e}")
        payload = image_service.image_payload(record)
        dup = image_service.find_duplicate_on_other_lot(db, record.sha256, lot.id)
        if dup:
            payload["duplicate_of_lot_id"] = dup
        created.append(payload)
    return {"images": created}


@router.post("/drafts/{draft_id}")
async def upload_draft_images(
    draft_id: int,
    files: List[UploadFile] = File(...),
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    draft = _get_draft_or_404(db, draft_id)
    if draft.fisher_id != current_user.id and not _is_admin(current_user):
        raise HTTPException(status_code=403, detail="Only the draft owner or an admin can add photos")

    created = []
    for f in files:
        data = await _read_upload(f)
        try:
            record = image_service.process_and_store_image(
                db, data,
                draft_id=draft.id,
                kind=ImageKind.CATCH.value,
                uploaded_by_user_id=current_user.id,
                channel="web_admin" if _is_admin(current_user) else "web_fisher",
            )
        except ImageValidationError as e:
            raise HTTPException(status_code=400, detail=f"{f.filename}: {e}")
        created.append(image_service.image_payload(record))
    return {"images": created}


@router.post("/inspections/{inspection_id}")
async def upload_inspection_images(
    inspection_id: int,
    files: List[UploadFile] = File(...),
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Inspector/field-agent photography taken at grading time."""
    if not _is_admin(current_user):
        raise HTTPException(status_code=403, detail="Admin only")
    inspection = db.query(QualityInspection).filter(QualityInspection.id == inspection_id).first()
    if not inspection:
        raise HTTPException(status_code=404, detail="Inspection not found")

    created = []
    for f in files:
        data = await _read_upload(f)
        try:
            record = image_service.process_and_store_image(
                db, data,
                inspection_id=inspection.id,
                lot_id=inspection.lot_id,
                kind=ImageKind.INSPECTION.value,
                uploaded_by_user_id=current_user.id,
                channel="web_admin",
            )
        except ImageValidationError as e:
            raise HTTPException(status_code=400, detail=f"{f.filename}: {e}")
        created.append(image_service.image_payload(record))
    return {"images": created}


# ── LIST ─────────────────────────────────────────────────────────────

@router.get("/lots/{lot_id}")
def list_lot_images(
    lot_id: int,
    current_user = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    lot = _get_lot_or_404(db, lot_id)
    is_owner_or_admin = bool(current_user) and (
        current_user.id == lot.source_user_id or _is_admin(current_user)
    )
    if not is_owner_or_admin and not _lot_is_public(lot):
        # Same rule as the rest of the marketplace: a private/pending
        # lot's photos are invisible to anyone but its owner and admins.
        raise HTTPException(status_code=404, detail="Lot not found")

    images = (
        db.query(CatchImage)
        .filter(CatchImage.lot_id == lot_id, CatchImage.status == ImageStatus.ACTIVE.value)
        .order_by(CatchImage.is_primary.desc(), CatchImage.sort_order.asc())
        .all()
    )
    return {"images": [image_service.image_payload(i) for i in images]}


@router.get("/drafts/{draft_id}")
def list_draft_images(
    draft_id: int,
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    draft = _get_draft_or_404(db, draft_id)
    if draft.fisher_id != current_user.id and not _is_admin(current_user):
        raise HTTPException(status_code=403, detail="Not authorized to view these photos")
    images = (
        db.query(CatchImage)
        .filter(CatchImage.draft_id == draft_id, CatchImage.status == ImageStatus.ACTIVE.value)
        .order_by(CatchImage.is_primary.desc(), CatchImage.sort_order.asc())
        .all()
    )
    return {"images": [image_service.image_payload(i) for i in images]}


# ── MANAGE ONE IMAGE ───────────────────────────────────────────────────

def _get_image_or_404(db: Session, image_id: str) -> CatchImage:
    image = db.query(CatchImage).filter(CatchImage.image_uuid == image_id).first()
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")
    return image


def _owns_image(db: Session, image: CatchImage, user) -> bool:
    if image.lot_id:
        lot = db.query(InventoryLot).filter(InventoryLot.id == image.lot_id).first()
        return bool(lot) and lot.source_user_id == user.id
    if image.draft_id:
        draft = db.query(CatchDraft).filter(CatchDraft.id == image.draft_id).first()
        return bool(draft) and draft.fisher_id == user.id
    return False


@router.patch("/{image_id}")
def update_image(
    image_id: str,
    is_primary: Optional[bool] = Form(None),
    sort_order: Optional[int] = Form(None),
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    image = _get_image_or_404(db, image_id)
    if not _is_admin(current_user) and not _owns_image(db, image, current_user):
        raise HTTPException(status_code=403, detail="Not authorized to edit this photo")

    if sort_order is not None:
        image.sort_order = sort_order
        db.commit()
    if is_primary:
        image_service.set_primary(db, image)

    db.refresh(image)
    return image_service.image_payload(image)


@router.delete("/{image_id}")
def delete_image(
    image_id: str,
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    image = _get_image_or_404(db, image_id)
    is_admin = _is_admin(current_user)

    if not is_admin:
        if not _owns_image(db, image, current_user):
            raise HTTPException(status_code=403, detail="Not authorized to delete this photo")
        if image.lot_id:
            lot = db.query(InventoryLot).filter(InventoryLot.id == image.lot_id).first()
            if lot and _lot_is_public(lot):
                raise HTTPException(
                    status_code=403,
                    detail="This lot is already public — only an admin can remove its photos now",
                )

    image_service.soft_delete_image(db, image)
    return {"status": "removed", "id": image_id}


@router.post("/{image_id}/verify")
def verify_image(
    image_id: str,
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not _is_admin(current_user):
        raise HTTPException(status_code=403, detail="Admin only")
    image = _get_image_or_404(db, image_id)
    image_service.verify_image(db, image, current_user.id)
    db.refresh(image)
    return image_service.image_payload(image)


# ── SPECIES CATALOGUE (admin) ──────────────────────────────────────────

@router.post("/species-images")
async def add_species_catalog_image(
    species: str = Form(...),
    alt_text: Optional[str] = Form(None),
    credit: Optional[str] = Form(None),
    license: Optional[str] = Form(None),
    is_primary: bool = Form(True),
    file: UploadFile = File(...),
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.config import settings
    if not _is_admin(current_user):
        raise HTTPException(status_code=403, detail="Admin only")
    if not settings.MEDIA_BUCKET:
        raise HTTPException(status_code=400, detail="Media storage is not configured yet")

    data = await _read_upload(file)
    image_service._sniff_mime(data)  # validates/raises before we touch storage
    img = image_service._load_and_verify(data)
    key = image_service.normalize_species_key(species)
    storage_key = f"catalogue/{key}/{uuid4()}.jpg"

    s3 = image_service._s3_client()
    s3.put_object(
        Bucket=settings.MEDIA_BUCKET,
        Key=storage_key,
        Body=image_service._resize_strip(img, image_service.MEDIUM_MAX_PX),
        ContentType="image/jpeg",
    )

    if is_primary:
        db.query(SpeciesCatalogImage).filter(
            SpeciesCatalogImage.species_key == key
        ).update({SpeciesCatalogImage.is_primary: False})

    record = SpeciesCatalogImage(
        species_key=key, storage_key=storage_key,
        alt_text=alt_text, credit=credit, license=license,
        is_primary=is_primary, is_active=True,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return {
        "id": record.id, "species_key": record.species_key,
        "url": image_service.build_url(record.storage_key),
        "is_primary": record.is_primary,
    }


@router.get("/species-images")
def list_species_catalog_images(
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not _is_admin(current_user):
        raise HTTPException(status_code=403, detail="Admin only")
    rows = db.query(SpeciesCatalogImage).order_by(
        SpeciesCatalogImage.species_key, SpeciesCatalogImage.sort_order
    ).all()
    return {
        "images": [
            {
                "id": r.id, "species_key": r.species_key,
                "url": image_service.build_url(r.storage_key),
                "alt_text": r.alt_text, "credit": r.credit, "license": r.license,
                "is_primary": r.is_primary, "is_active": r.is_active,
            }
            for r in rows
        ]
    }


@router.delete("/species-images/{image_id}")
def delete_species_catalog_image(
    image_id: int,
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not _is_admin(current_user):
        raise HTTPException(status_code=403, detail="Admin only")
    row = db.query(SpeciesCatalogImage).filter(SpeciesCatalogImage.id == image_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Not found")
    row.is_active = False
    db.commit()
    return {"status": "removed", "id": image_id}
