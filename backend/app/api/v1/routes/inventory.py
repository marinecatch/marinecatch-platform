# app/api/v1/routes/inventory.py
#
# WHY THIS FILE EXISTS:
# Handles all HTTP requests for inventory lots.
# Replaces the old fish.py marketplace logic with
# a proper inventory system supporting all 3 modes.
#
# Public endpoints (no login):
#   GET /inventory          → browse available lots
#   GET /inventory/{id}     → single lot details
#
# Protected endpoints (login required):
#   POST /inventory         → fisher/supplier creates lot
#   GET  /inventory/my-lots → fisher sees their own lots
#   POST /inventory/{id}/reserve → reserve stock for order

from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import Optional
from app.database.connection import get_db
from app.services.inventory_service import (
    create_inventory_lot,
    get_available_lots,
    get_lot_by_id,
    get_lots_by_fisher,
    reserve_stock,
    release_stock,
)
from app.api.v1.routes.users import get_current_user
from app.services import pricing_service
from app.services import listing_rules
from types import SimpleNamespace
from datetime import datetime, timezone
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

_optional_bearer = HTTPBearer(auto_error=False)


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_optional_bearer),
    db: Session = Depends(get_db),
):
    """The signed-in user if there is a valid token; otherwise None (anonymous)."""
    if not credentials:
        return None
    from app.core.security import decode_token
    from app.services.user_service import get_user_by_id
    payload = decode_token(credentials.credentials)
    if not payload:
        return None
    return get_user_by_id(db, payload["user_id"])
from app.models.inventory_lot import InventoryLot, LotStatus
from app.models.user import User
from app.services.ledger_service import record_stock_purchase
from app.services.settlement_rules import purchase_due_days
from app.models.quality_inspection import QualityInspection
from app.services import image_service
from app.models.catch_image import CatchImage, ImageStatus

router = APIRouter(prefix="/inventory", tags=["Inventory"])

# ── PUBLIC — browse available lots ───────────────────────────────
@router.get("/")
def browse_inventory(
    species:          Optional[str]   = Query(None),
    landing_site:     Optional[str]   = Query(None),
    condition:        Optional[str]   = Query(None),
    grade:            Optional[str]   = Query(None),
    min_weight_kg:    Optional[float] = Query(None),
    max_price_per_kg: Optional[float] = Query(None),
    page:             int             = Query(1, ge=1),
    page_size:        int             = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user = Depends(get_optional_user),
):
    """
    Browse all available seafood inventory.
    Public — no login required. A signed-in buyer whose organization is
    approved for wholesale also gets wholesale_price_per_kg and its
    conditions on lots that have a wholesale price.

    Examples:
    /api/v1/inventory?species=tuna
    /api/v1/inventory?landing_site=kibuyuni
    /api/v1/inventory?condition=fresh&max_price_per_kg=800
    /api/v1/inventory?species=prawns&grade=A
    """
    skip = (page - 1) * page_size
    lots = get_available_lots(
        db,
        species=          species,
        landing_site=     landing_site,
        condition=        condition,
        grade=            grade,
        min_weight_kg=    min_weight_kg,
        max_price_per_kg= max_price_per_kg,
        skip=             skip,
        limit=            page_size,
    )

    wholesale = pricing_service.browse_wholesale_info(
        db, getattr(current_user, "id", None), lots)

    return {
        "page":      page,
        "page_size": page_size,
        "count":     len(lots),
        "lots": [
            {
                **wholesale.get(lot.id, {"price_tier": "retail"}),
                "id":                   lot.id,
                "lot_number":           lot.lot_number,
                "traceability_code":    lot.traceability_code,
                "species":              lot.species,
                "product_form":         lot.product_form,
                "weight_kg":            lot.weight_kg,
                "available_kg":         lot.available_kg,
                "selling_price_per_kg": lot.selling_price_per_kg,
                "total_value_kes":      round(
                    lot.available_kg * lot.selling_price_per_kg, 2
                ),
                "grade":                lot.grade,
                "condition":            lot.condition,
                "landing_site":         lot.landing_site,
                "source_name":          lot.source_name,
                "catch_date":           lot.catch_date,
                "ownership_type":       lot.ownership_type,
                "fulfillment_mode":     lot.fulfillment_mode,
                "estimated_expiry":     lot.estimated_expiry,
                "notes":                lot.notes,
                **image_service.lot_image_payload(db, lot),
            }
            for lot in lots
        ]
    }


@router.get("/admin/all")
def admin_list_all_lots(
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """
    Admin sees every lot regardless of status or marketplace visibility —
    available, reserved, withdrawn, sold, spoiled, everything. The public
    browse endpoint deliberately only shows available/visible stock; this
    is the admin management view that needs the full picture.
    """
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")

    query = db.query(InventoryLot)
    if status_filter:
        query = query.filter(InventoryLot.lot_status == status_filter)

    lots = query.order_by(InventoryLot.created_at.desc()).all()

    return {
        "count": len(lots),
        "lots": [
            {
                "id":                   lot.id,
                "lot_number":           lot.lot_number,
                "traceability_code":    lot.traceability_code,
                "species":              lot.species,
                "weight_kg":            lot.weight_kg,
                "available_kg":         lot.available_kg,
                "reserved_kg":          lot.reserved_kg,
                "selling_price_per_kg": lot.selling_price_per_kg,
                "wholesale_price_per_kg": (float(lot.wholesale_price_per_kg)
                                           if lot.wholesale_price_per_kg is not None else None),
                "purchase_price_per_kg": lot.purchase_price_per_kg,
                "landed_cost_per_kg":   (float(lot.landed_cost_per_kg)
                                         if lot.landed_cost_per_kg is not None else None),
                "min_price_per_kg":     lot.min_price_per_kg,
                "grade":                lot.grade,
                "condition":            lot.condition,
                "landing_site":         lot.landing_site,
                "source_name":          lot.source_name,
                "catch_date":           lot.catch_date,
                "ownership_type":       lot.ownership_type,
                "lot_status":           lot.lot_status,
                "visibility":           lot.visibility,
                "product_form":         lot.product_form,
                "notes":                lot.notes,
                "image_count":          image_service.lot_image_payload(db, lot)["image_count"],
            }
            for lot in lots
        ]
    }

# ── PUBLIC — traceability lookup by code (for QR codes / trace page) ────
@router.get("/trace/{traceability_code}")
def get_trace_by_code(traceability_code: str, db: Session = Depends(get_db)):
    """
    Public traceability lookup — no login required.
    Powers the QR-code trace page so buyers, partners, or auditors
    can verify a lot's full chain from catch to listing.
    """
    lot = db.query(InventoryLot).filter(
        InventoryLot.traceability_code == traceability_code
    ).first()

    if not lot:
        raise HTTPException(status_code=404, detail="Traceability record not found")

    inspection = db.query(QualityInspection).filter(
        QualityInspection.lot_id == lot.id
    ).first()

    # Enriched ESG catch data, when the fisher logged it with additional
    # details (currently only the web portal writes this — WhatsApp catch
    # logging doesn't yet, so this will be null for most WhatsApp-logged lots).
    from app.models.esg import CatchEvent
    catch_event = db.query(CatchEvent).filter(
        CatchEvent.lot_id == lot.id
    ).first()

    return {
        "lot_number":            lot.lot_number,
        "traceability_code":     lot.traceability_code,
        "species":                lot.species,
        "product_form":           lot.product_form,
        "grade":                  lot.grade,
        "condition":              lot.condition,
        "weight_kg":              lot.weight_kg,
        "source_name":            lot.source_name,
        "landing_site":           lot.landing_site,
        "catch_date":             lot.catch_date,
        "landing_date":           lot.landing_date,
        "vessel_name":            lot.vessel_name,
        "vessel_reg":             lot.vessel_reg,
        "bmu_reference":          lot.bmu_reference,
        "gear_type":              lot.gear_type,
        "ownership_type":         lot.ownership_type,
        "lot_status":             lot.lot_status,
        "processed_form":         lot.processed_form,
        "processed_weight_kg":    lot.processed_weight_kg,
        "processed_at":           lot.processed_at,
        "processing_notes":       lot.processing_notes,
        "iuu_risk_flag":          lot.iuu_risk_flag,
        "sustainability_notes":   lot.sustainability_notes,
        "created_at":             lot.created_at,
        "inspection": {
            "status":         inspection.status,
            "grade":          inspection.grade,
            "inspector_name": inspection.inspector_name,
            "temperature_c":  inspection.temperature_c,
            "inspected_at":   inspection.inspected_at,
            "disposition":    inspection.disposition,
        } if inspection else None,
        "catch_details": {
            "gps_lat":              catch_event.gps_lat_catch,
            "gps_lng":              catch_event.gps_lng_catch,
            "fishing_ground":       catch_event.fishing_ground,
            "catch_method":         catch_event.catch_method,
            "crew_size":            catch_event.crew_size,
            "female_crew_count":    catch_event.female_crew_count,
            "trip_duration_days":   catch_event.trip_duration_days,
            "fishing_permit_no":    catch_event.fishing_permit_no,
            "is_cross_border":      catch_event.is_cross_border,
            "origin_country":       catch_event.origin_country,
            "iuu_risk_level":       catch_event.iuu_risk_level,
            "temperature_at_landing": catch_event.temperature_at_landing_celsius,
            "ice_used":             catch_event.ice_used,
        } if catch_event else None,
        **image_service.lot_image_payload(db, lot),
        "images": [
            image_service.image_payload(img)
            for img in db.query(CatchImage)
                .filter(CatchImage.lot_id == lot.id, CatchImage.status == ImageStatus.ACTIVE.value)
                .order_by(CatchImage.is_primary.desc(), CatchImage.sort_order.asc())
                .all()
        ],
    }

class ProcessingUpdate(BaseModel):
    processed_form: str
    processed_weight_kg: float
    processing_notes: str | None = None
    processing_cost_kes: float | None = None   # total for the lot; blank = use the default rate


@router.get("/{lot_id}/processing/preview")
def preview_processing(
    lot_id: int,
    form: str,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """What the starting estimates say for this lot and form (pre-fills the modal)."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    lot = db.query(InventoryLot).filter(InventoryLot.id == lot_id).first()
    if not lot:
        raise HTTPException(status_code=404, detail="Lot not found")
    from app.models.pricing import ProcessingDefault
    from app.services import processing_service
    default = processing_service.match_default(
        db.query(ProcessingDefault).all(), lot.species, form)
    exp = processing_service.expected(default, lot.weight_kg)
    return {
        "found": default is not None,
        "input_kg": lot.weight_kg,
        "yield_pct": float(default.yield_pct) if default else None,
        "cost_per_input_kg_kes": float(default.cost_per_input_kg_kes) if default else None,
        "expected_weight_kg": exp[0] if exp else None,
        "expected_cost_kes": exp[1] if exp else None,
    }


@router.patch("/{lot_id}/processing")
def record_processing(
    lot_id: int,
    payload: ProcessingUpdate,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """
    Records post-landing processing (gutting, cutting, peeling) done by
    MarineCatch before cold storage. Admin only.

    For a MarineCatch-owned lot the stock becomes the processed weight and
    the lot's cost per kg is recalculated over it, so a kilo of cubes carries
    the cost of the trim. Marketplace lots are only recorded.
    """
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")

    lot = db.query(InventoryLot).filter(InventoryLot.id == lot_id).first()
    if not lot:
        raise HTTPException(status_code=404, detail="Lot not found")

    from app.models.inventory_lot import ProductForm
    from app.services import processing_service, pricing_service
    try:
        ProductForm(payload.processed_form)
    except ValueError:
        raise HTTPException(status_code=400, detail="Unknown product form")

    try:
        result = processing_service.apply_processing(
            db, lot, payload.processed_form, payload.processed_weight_kg,
            payload.processing_cost_kes, payload.processing_notes)
    except processing_service.ProcessingError as e:
        db.rollback()
        raise HTTPException(status_code=e.status, detail=str(e))

    price_check = None
    suggestion = None
    if result["mode"] == "traded":
        try:
            price_check = pricing_service.check_price(db, lot, lot.selling_price_per_kg)
            suggestion = pricing_service.suggest_prices(db, lot)
        except Exception:
            price_check = suggestion = None

    db.commit()
    db.refresh(lot)

    return {
        "lot_id":              lot.id,
        "lot_number":          lot.lot_number,
        "processed_form":      lot.processed_form,
        "processed_weight_kg": lot.processed_weight_kg,
        "processed_at":        lot.processed_at,
        "processing_notes":    lot.processing_notes,
        "available_kg":        lot.available_kg,
        **result,
        "price_check":         price_check,
        "suggested_prices":    suggestion,
    }

class LotActionRequest(BaseModel):
    action: str  # update_price | mark_reserved | withdraw | relist | report_spoilage | report_partial_sale
    selling_price_per_kg: Optional[float] = None
    sold_kg:               Optional[float] = None
    notes:                  Optional[str]  = None
    override_reason:        Optional[str]  = None  # admin only, for a price below the floor


@router.post("/{lot_id}/action")
def lot_action(
    lot_id:  int,
    payload: LotActionRequest,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """
    Fisher-facing lot management. Scoped to lots the fisher owns.
    Admins can also call this on any lot.
    """
    lot = get_lot_by_id(db, lot_id)
    if not lot:
        raise HTTPException(status_code=404, detail="Lot not found")

    is_owner = lot.source_user_id == current_user.id
    is_admin = str(current_user.role).lower() in ["admin", "userrole.admin"]
    if not (is_owner or is_admin):
        raise HTTPException(status_code=403, detail="You can only manage your own lots")

    action = payload.action
    price_check = None

    if action == "update_price":
        if not is_admin and lot.price_set_at is not None:
            raise HTTPException(
                status_code=403,
                detail="MarineCatch has confirmed the price for this lot after "
                       "inspection. Contact us if it needs to change.")
        if not payload.selling_price_per_kg or payload.selling_price_per_kg <= 0:
            raise HTTPException(status_code=400, detail="Valid selling_price_per_kg required")
        price_check = pricing_service.enforce_price(
            db, lot, payload.selling_price_per_kg, user=current_user,
            override_reason=payload.override_reason,
            old_price=lot.selling_price_per_kg)
        lot.selling_price_per_kg = payload.selling_price_per_kg
        if is_admin:
            # MarineCatch's confirmed price; the seller's own price stays as listed.
            lot.price_set_by, lot.price_set_at = current_user.id, datetime.now(timezone.utc)
        else:
            lot.asking_price_per_kg = payload.selling_price_per_kg

    elif action == "mark_reserved":
        lot.lot_status = LotStatus.RESERVED

    elif action == "withdraw":
        lot.visibility = "private"

    elif action == "relist":
        from app.models.quality_inspection import QualityInspection
        passed = db.query(QualityInspection).filter(
            QualityInspection.lot_id == lot.id,
            QualityInspection.status.in_(["passed", "conditional"]),
        ).first()
        if not passed:
            raise HTTPException(
                status_code=400,
                detail="This lot has no passing quality inspection on record — it cannot be relisted until it is inspected."
            )
        lot.visibility = "public"
        if lot.lot_status == LotStatus.RESERVED:
            lot.lot_status = LotStatus.AVAILABLE


    elif action == "report_spoilage":
        lot.lot_status = LotStatus.SPOILED
        lot.available_kg = 0
        if payload.notes:
            lot.notes = payload.notes

    elif action == "report_partial_sale":
        if not payload.sold_kg or payload.sold_kg <= 0:
            raise HTTPException(status_code=400, detail="Valid sold_kg required")
        if payload.sold_kg > lot.available_kg:
            raise HTTPException(status_code=400, detail=f"Cannot report {payload.sold_kg}kg sold — only {lot.available_kg}kg available")
        lot.available_kg -= payload.sold_kg
        lot.lot_status = LotStatus.SOLD if lot.available_kg <= 0 else LotStatus.PARTIALLY_SOLD
        if payload.notes:
            lot.notes = payload.notes

    else:
        raise HTTPException(status_code=400, detail=f"Unknown action: {action}")

    db.commit()
    db.refresh(lot)

    response = {
        "success":              True,
        "lot_number":           lot.lot_number,
        "lot_status":           lot.lot_status,
        "visibility":           lot.visibility,
        "available_kg":         lot.available_kg,
        "selling_price_per_kg": lot.selling_price_per_kg,
    }
    if price_check and price_check.get("price_warning"):
        response["price_warning"] = price_check["price_warning"]
    return response

# ── DELETE a lot (mistaken or demo listing) ───────────────────────
# Withdraw only hides a lot; the record stays in stock value. Delete removes
# it, and is refused when any order, payment or other business record
# depends on it (app/services/lot_deletion.py has the rules).

class LotDeleteRequest(BaseModel):
    reason: Optional[str] = None


def _is_admin(user) -> bool:
    return str(getattr(user, "role", "")).lower() in ["admin", "userrole.admin"]


def _delete_error(reasons):
    return HTTPException(
        status_code=409,
        detail="This lot cannot be deleted: " + "; ".join(reasons)
               + ". Use Withdraw instead.")


@router.delete("/{lot_id}")
def delete_lot_route(
    lot_id: int,
    payload: Optional[LotDeleteRequest] = None,
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.services import lot_deletion
    lot = get_lot_by_id(db, lot_id)
    if not lot:
        raise HTTPException(status_code=404, detail="Lot not found")

    admin = _is_admin(current_user)
    if not (admin or lot.source_user_id == current_user.id):
        raise HTTPException(status_code=403, detail="You can only delete your own lots")
    owned = getattr(lot.ownership_type, "value", lot.ownership_type) == "marinecatch_owned"
    if owned and not admin:
        raise HTTPException(
            status_code=403,
            detail="Lots bought by MarineCatch can only be deleted by an admin")

    try:
        snap = lot_deletion.delete_lot(
            db, lot_id, current_user.id, payload.reason if payload else None)
    except lot_deletion.LotDeleteBlocked as e:
        raise _delete_error(e.reasons)
    if snap is None:
        raise HTTPException(status_code=404, detail="Lot not found")
    return {"success": True, "deleted": snap["lot_number"]}


@router.get("/admin/clear-preview")
def clear_preview(
    older_than_days: int = Query(14, ge=0, le=3650),
    limit: int = Query(300, ge=1, le=500),
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Admin. Read-only: lists lots created more than `older_than_days` ago and
    says for each whether it can be deleted, or why not. Nothing is changed.
    """
    from datetime import timedelta
    from app.services import lot_deletion
    if not _is_admin(current_user):
        raise HTTPException(status_code=403, detail="Admin only")
    cutoff = datetime.now(timezone.utc) - timedelta(days=older_than_days)
    lots = (db.query(InventoryLot)
            .filter(InventoryLot.created_at < cutoff)
            .order_by(InventoryLot.id).limit(limit).all())
    deletable, blocked = [], []
    for lot in lots:
        plan = lot_deletion.plan_for(db, lot)
        row = {
            "id": lot.id, "lot_number": lot.lot_number, "species": lot.species,
            "weight_kg": lot.weight_kg, "available_kg": lot.available_kg,
            "lot_status": str(getattr(lot.lot_status, "value", lot.lot_status)),
            "visibility": lot.visibility,
            "created_at": lot.created_at,
        }
        if plan.allowed:
            deletable.append(row)
        else:
            blocked.append({**row, "reasons": plan.blockers})
    return {
        "older_than_days": older_than_days,
        "checked": len(lots),
        "deletable_count": len(deletable),
        "blocked_count": len(blocked),
        "deletable": deletable,
        "blocked": blocked,
    }


class LotClearRequest(BaseModel):
    lot_ids: list[int]
    confirm: bool = False
    reason: Optional[str] = None


@router.post("/admin/clear")
def clear_lots(
    payload: LotClearRequest,
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Admin. Deletes exactly the lots listed, each in its own transaction, and
    reports what was deleted and what was refused. Needs confirm=true.
    """
    from app.services import lot_deletion
    if not _is_admin(current_user):
        raise HTTPException(status_code=403, detail="Admin only")
    if not payload.confirm:
        raise HTTPException(status_code=400, detail="Send confirm=true to delete")
    ids = list(dict.fromkeys(payload.lot_ids))
    if not ids:
        raise HTTPException(status_code=400, detail="lot_ids is empty")
    if len(ids) > 300:
        raise HTTPException(status_code=400, detail="At most 300 lots per request")

    deleted, refused = [], []
    for lot_id in ids:
        try:
            snap = lot_deletion.delete_lot(
                db, lot_id, current_user.id, payload.reason or "bulk clear")
            if snap is None:
                refused.append({"id": lot_id, "reasons": ["not found"]})
            else:
                deleted.append(snap["lot_number"])
        except lot_deletion.LotDeleteBlocked as e:
            refused.append({"id": lot_id, "reasons": e.reasons})
    return {"deleted_count": len(deleted), "deleted": deleted,
            "refused_count": len(refused), "refused": refused}


# ── PUBLIC — single lot detail ────────────────────────────────────
@router.get("/{lot_id}")
def get_lot(lot_id: int, db: Session = Depends(get_db),
            current_user = Depends(get_optional_user)):
    """
    Get details of one inventory lot. Public lots only, without internal
    pricing floors or fee settings; admins see the full record.
    """
    from app.services import lot_detail_view
    lot = get_lot_by_id(db, lot_id)
    role = getattr(current_user, "role", None)
    if not lot or not lot_detail_view.can_view(role, lot.visibility):
        raise HTTPException(status_code=404, detail="Lot not found")

    return lot_detail_view.shape({
        "id":                          lot.id,
        "lot_number":                  lot.lot_number,
        "traceability_code":           lot.traceability_code,
        "batch_number":                lot.batch_number,
        "species":                     lot.species,
        "product_form":                lot.product_form,
        "weight_kg":                   lot.weight_kg,
        "available_kg":                lot.available_kg,
        "reserved_kg":                 lot.reserved_kg,
        "grade":                       lot.grade,
        "condition":                   lot.condition,
        "source_name":                 lot.source_name,
        "landing_site":                lot.landing_site,
        "catch_date":                  lot.catch_date,
        "landing_date":                lot.landing_date,
        "vessel_reg":                  lot.vessel_reg,
        "vessel_name":                 lot.vessel_name,
        "bmu_reference":               lot.bmu_reference,
        "gear_type":                   lot.gear_type,
        "ownership_type":              lot.ownership_type,
        "selling_price_per_kg":        lot.selling_price_per_kg,
        "min_price_per_kg":            lot.min_price_per_kg,
        "cold_storage_fee_per_kg_per_day": lot.cold_storage_fee_per_kg_per_day,
        "handling_fee_kes":            lot.handling_fee_kes,
        "qa_fee_kes":                  lot.qa_fee_kes,
        "fulfillment_mode":            lot.fulfillment_mode,
        "logistics_responsibility":    lot.logistics_responsibility,
        "lot_status":                  lot.lot_status,
        "estimated_expiry":            lot.estimated_expiry,
        "iuu_risk_flag":               lot.iuu_risk_flag,
        "notes":                       lot.notes,
        "created_at":                  lot.created_at,
        **image_service.lot_image_payload(db, lot),
        "images": [
            image_service.image_payload(img)
            for img in db.query(CatchImage)
                .filter(CatchImage.lot_id == lot.id, CatchImage.status == ImageStatus.ACTIVE.value)
                .order_by(CatchImage.is_primary.desc(), CatchImage.sort_order.asc())
                .all()
        ],
    }, role)

# ── PROTECTED — fisher creates lot ───────────────────────────────
@router.post("/", status_code=201)
def create_lot(
    species:              str,
    weight_kg:            float,
    selling_price_per_kg: float,
    landing_site:         str,
    catch_date:           Optional[str]   = None,
    landing_date:         Optional[str]   = None,
    condition:            str   = "fresh",
    product_form:         str   = "whole_ungutted",
    ownership_type:       str   = "marketplace",
    purchase_price_per_kg: Optional[float] = None,
    min_price_per_kg:     Optional[float] = None,
    fisher_user_id:       Optional[int]   = None,
    vessel_reg:           Optional[str]   = None,
    vessel_name:          Optional[str]   = None,
    bmu_reference:        Optional[str]   = None,
    gear_type:            Optional[str]   = None,
    notes:                Optional[str]   = None,
    cold_storage_id:      Optional[int]   = None,
    storage_location:     Optional[str]   = None,
    supplier_user_id:     Optional[int]   = None,
    purchase_terms:       str             = "paid",
    override_reason:      Optional[str]   = None,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """
    Fisher or supplier creates a new inventory lot.
    Requires login — fisher or supplier role only.

    Example:
    Abdalla Masudi lists 40kg fresh octopus from Kibuyuni.
    System auto-generates lot number and traceability code.
    """
    if current_user.role not in ["fisher", "supplier", "admin"]:
        raise HTTPException(
            status_code=403,
            detail=f"Only fishers and suppliers can create listings. Your role: {current_user.role}"
        )

    VALID_OWNERSHIP = ["marketplace", "marinecatch_owned", "consignment", "contract_reserved"]
    if ownership_type not in VALID_OWNERSHIP:
        raise HTTPException(status_code=400, detail=f"Invalid ownership_type. Use one of: {', '.join(VALID_OWNERSHIP)}")
    # Fishers and suppliers list stock that must pass inspection first. The
    # other ownership types go on sale at once, so they are for admin only.
    if current_user.role != "admin" and ownership_type not in ("marketplace", "consignment"):
        raise HTTPException(
            status_code=403,
            detail="Only an admin can create this type of listing")

    # Owned stock bought on credit: the unpaid purchase is a debt to the
    # supplier. Checked first so a bad request never leaves a half-made lot.
    try:
        owes_supplier = (
            ownership_type == "marinecatch_owned"
            and purchase_due_days(purchase_terms) is not None
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if owes_supplier:
        if current_user.role != "admin":
            raise HTTPException(status_code=403, detail="Only admin can record a credit purchase")
        if not supplier_user_id or not db.query(User).filter(User.id == supplier_user_id).first():
            raise HTTPException(status_code=400, detail="supplier_user_id of an existing user is required for a credit purchase")
    # When an admin creates a lot on behalf of a specific fisher (marketplace
    # or consignment stock), attribute it to that fisher, not the admin.
    # Self-service fisher/supplier creation is unchanged — always their own id.
    source_user_id = current_user.id
    source_name     = current_user.name
    if current_user.role == "admin" and fisher_user_id and ownership_type in ("marketplace", "consignment"):
        fisher = db.query(User).filter(User.id == fisher_user_id).first()
        if not fisher:
            raise HTTPException(status_code=404, detail="Selected fisher not found")
        source_user_id = fisher.id
        source_name     = fisher.name

        # Gate: fisher/consignment stock goes through inspection first.
    # MarineCatch-owned stock is already physically inspected as part
    # of purchase, so it can list immediately.
    initial_visibility = listing_rules.initial_visibility(ownership_type)
    # Price floor check (warn or enforce, per PRICING_ENFORCEMENT)
    price_check = pricing_service.enforce_price(
        db,
        SimpleNamespace(
            id=None, lot_number=None, ownership_type=ownership_type,
            purchase_price_per_kg=purchase_price_per_kg, landed_cost_per_kg=None,
            cold_storage_fee_per_kg_per_day=0, min_price_per_kg=min_price_per_kg),
        selling_price_per_kg, user=current_user, override_reason=override_reason)

    lot = create_inventory_lot(
        db=                   db,
        source_user_id=       source_user_id,
        source_name=          source_name,
        species=              species,
        weight_kg=            weight_kg,
        selling_price_per_kg= selling_price_per_kg,
        landing_site=         landing_site,
        ownership_type=       ownership_type,
        visibility=           initial_visibility,
        catch_date=           catch_date,
        landing_date=         landing_date,
        purchase_price_per_kg=purchase_price_per_kg,
        min_price_per_kg=     min_price_per_kg,
        product_form=         product_form,
        condition=            condition,
        vessel_reg=           vessel_reg,
        vessel_name=          vessel_name,
        bmu_reference=        bmu_reference,
        gear_type=            gear_type,
        cold_storage_id=      cold_storage_id,
        storage_location=     storage_location,
        notes=                notes,
    )
    if owes_supplier:
        record_stock_purchase(db, lot, supplier_user_id, purchase_terms)

    if price_check.get("_audit"):
        pricing_service.record_breach(db, lot, price_check)
        db.commit()

    response = {
        "success":          True,
        "id":               lot.id,
        "lot_number":       lot.lot_number,
        "traceability_code":lot.traceability_code,
        "species":          lot.species,
        "weight_kg":        lot.weight_kg,
        "selling_price_per_kg": lot.selling_price_per_kg,
        "total_value_kes":  round(lot.weight_kg * lot.selling_price_per_kg, 2),
        "estimated_expiry": lot.estimated_expiry,
        "lot_status":       lot.lot_status,
        "message":          f"Lot {lot.lot_number} created successfully"
    }
    if price_check.get("price_warning"):
        response["price_warning"] = price_check["price_warning"]
    return response

# ── PROTECTED — fisher sees their lots ───────────────────────────
@router.get("/my-lots/list")
def get_my_lots(
    include_sold: bool   = Query(False),
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """
    Fisher or supplier sees all their inventory lots.
    Shows earnings summary.
    """
    from app.services.lot_display import is_listed, display_status
    lots = get_lots_by_fisher(db, current_user.id, include_sold)

    # Totals count only stock buyers can actually buy: withdrawn, sold or
    # spoiled lots are not "listed".
    listed = [l for l in lots if is_listed(l)]
    total_available_kg    = sum(l.available_kg for l in listed)
    # The fisher is shown what they will receive, not the buyer price.
    from app.services import fisher_pricing
    rate = pricing_service.load_policy(db, "coordinated", "retail").seller_commission
    views = {
        l.id: fisher_pricing.lot_price_view(
            l.selling_price_per_kg, l.asking_price_per_kg,
            l.price_set_at is not None, rate,
            pays_commission=pricing_service.mode_for(l) == "coordinated")
        for l in lots
    }
    expected_payout = sum(
        fisher_pricing.expected_payout_kes(l.available_kg, views[l.id]["payout_per_kg"])
        for l in listed
    )

    return {
        "fisher":               current_user.name,
        "total_lots":           len(lots),
        "listed_lots":          len(listed),
        "total_available_kg":   round(total_available_kg, 2),
        "expected_payout_kes":  round(expected_payout, 2),
        "lots": [
            {
                "id":               l.id,
                "lot_number":       l.lot_number,
                "traceability_code": l.traceability_code,
                "species":          l.species,
                "weight_kg":        l.weight_kg,
                "available_kg":     l.available_kg,
                "reserved_kg":      l.reserved_kg,
                **views[l.id],
                "lot_status":       l.lot_status,
                "visibility":       l.visibility,
                "is_listed":        is_listed(l),
                "display_status":   display_status(l),
                "catch_date":       l.catch_date,
                "estimated_expiry": l.estimated_expiry,
                "image_count":      image_service.lot_image_payload(db, l)["image_count"],
            }
            for l in lots
        ]
    }

# ── PROTECTED — calculate order value before placing ─────────────
@router.get("/{lot_id}/quote")
def get_lot_quote(
    lot_id: int,
    quantity_kg: float = Query(..., gt=0),
    db: Session = Depends(get_db),
    current_user = Depends(get_optional_user),
):
    """
    Calculate a buyer quote for a specific inventory lot.
    Does not reserve stock or create an order.
    """

    lot = get_lot_by_id(db, lot_id)

    if not lot:
        raise HTTPException(
            status_code=404,
            detail="Lot not found"
        )

    if lot.lot_status != LotStatus.AVAILABLE:
        raise HTTPException(
            status_code=400,
            detail=f"Lot is not available. Current status: {lot.lot_status}"
        )

    if quantity_kg > lot.available_kg:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Insufficient stock. "
                f"Available: {lot.available_kg}kg, "
                f"requested: {quantity_kg}kg"
            )
        )

    return pricing_service.build_quote(
        db, lot, quantity_kg,
        buyer_id=current_user.id if current_user else None)

# ── INTERNAL — reserve stock for an order ─────────────────────────
@router.post("/{lot_id}/reserve")
def reserve_lot(
    lot_id:      int,
    quantity_kg: float = Query(..., gt=0),
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """
    Reserve kg against a lot when an order is placed.
    Reduces available_kg immediately — prevents double-selling.
    NOT used by the real order flow (order_service.py calls reserve_stock()
    directly as a Python function). This HTTP route is kept for manual
    admin correction only — admin-gated, since it was previously public
    and unauthenticated, a real exploitable gap.
    """
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    lot = reserve_stock(db, lot_id, quantity_kg)
    return {
        "success":      True,
        "lot_number":   lot.lot_number,
        "species":      lot.species,
        "reserved_kg":  lot.reserved_kg,
        "available_kg": lot.available_kg,
        "lot_status":   lot.lot_status,
        "message":      f"{quantity_kg}kg reserved from {lot.lot_number}"
    }


# ── INTERNAL — release stock if order cancelled ───────────────────
@router.post("/{lot_id}/release")
def release_lot(
    lot_id:      int,
    quantity_kg: float = Query(..., gt=0),
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """
    Release reserved stock back to available.
    NOT used by the real cancel flow (order_service.py handles this
    directly). Kept for manual admin correction only — admin-gated,
    since it was previously public and unauthenticated, a real
    exploitable gap.
    """
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    lot = release_stock(db, lot_id, quantity_kg)
    return {
        "success":      True,
        "lot_number":   lot.lot_number,
        "available_kg": lot.available_kg,
        "reserved_kg":  lot.reserved_kg,
        "lot_status":   lot.lot_status,
        "message":      f"{quantity_kg}kg released back to available"
    }
# ── FULL FEE BREAKDOWN ────────────────────────────────────────────

@router.get("/{lot_id}/fees")
def get_fee_breakdown(
    lot_id:               int,
    quantity_kg:          float = Query(..., gt=0),
    storage_days:         int   = Query(1, ge=0),
    delivery_distance_km: float = Query(None),
    is_export_grade:      bool  = Query(False),
    db: Session = Depends(get_db),
    current_user = Depends(get_optional_user),
):
    """
    Full fee breakdown before placing an order.
    Shows every cost component separately.

    Used by:
    - Buyers to see total cost before confirming
    - Hotels to compare delivery options
    - Processors to calculate landed cost
    - Admin to verify fee accuracy
    """
    lot = get_lot_by_id(db, lot_id)
    if not lot:
        raise HTTPException(status_code=404, detail="Lot not found")

    if quantity_kg > lot.available_kg:
        raise HTTPException(
            status_code=400,
            detail=f"Only {lot.available_kg}kg available"
        )

    return pricing_service.build_quote(
        db, lot, quantity_kg, storage_days=storage_days,
        buyer_id=current_user.id if current_user else None)
    from pydantic import BaseModel

class LotUpdateRequest(BaseModel):
    selling_price_per_kg: Optional[float] = None
    min_price_per_kg:     Optional[float] = None
    lot_status:           Optional[str]   = None
    visibility:           Optional[str]   = None
    notes:                Optional[str]   = None
    weight_kg:            Optional[float] = None
    override_reason:      Optional[str]   = None  # for a price below the floor
    wholesale_price_per_kg: Optional[float] = None  # 0 clears it
    landed_cost_per_kg:     Optional[float] = None  # real cost, if known; 0 clears it

# ── ADMIN — suggested prices from cost ───────────────────────────
@router.get("/{lot_id}/price/suggest")
def suggest_lot_prices(
    lot_id: int,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """
    Suggested wholesale and retail price for a MarineCatch-owned lot, from
    its landed cost at the target margin, never below the floor. Nothing
    is saved; set the prices with PATCH /inventory/{id}.
    """
    if str(current_user.role).lower() not in ["admin", "userrole.admin"]:
        raise HTTPException(status_code=403, detail="Admin only")
    lot = get_lot_by_id(db, lot_id)
    if not lot:
        raise HTTPException(status_code=404, detail="Lot not found")
    result = pricing_service.suggest_prices(db, lot)
    if result is None:
        return {
            "lot_number": lot.lot_number,
            "suggestion": None,
            "message": ("No cost-based suggestion: this lot is the seller's "
                        "stock, or it has no purchase price or landed cost yet."),
        }
    result["lot_number"] = lot.lot_number
    result["current_retail_per_kg"] = lot.selling_price_per_kg
    result["current_wholesale_per_kg"] = lot.wholesale_price_per_kg
    return result


# ── PROTECTED — update lot (admin only) ──────────────────────────
@router.patch("/{lot_id}")
def update_lot(
    lot_id:  int,
    payload: LotUpdateRequest,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """Update inventory lot — used by Set Price in admin panel."""
    if str(current_user.role).lower() not in ["admin", "userrole.admin"]:
        raise HTTPException(status_code=403, detail="Admin only")

    lot = get_lot_by_id(db, lot_id)
    if not lot:
        raise HTTPException(status_code=404, detail="Lot not found")

    price_check = None
    if payload.min_price_per_kg is not None:
        lot.min_price_per_kg = payload.min_price_per_kg
    if payload.selling_price_per_kg is not None and payload.selling_price_per_kg > 0:
        price_check = pricing_service.enforce_price(
            db, lot, payload.selling_price_per_kg, user=current_user,
            override_reason=payload.override_reason,
            old_price=lot.selling_price_per_kg)
        lot.selling_price_per_kg = payload.selling_price_per_kg
        lot.price_set_by, lot.price_set_at = current_user.id, datetime.now(timezone.utc)
    if payload.landed_cost_per_kg is not None:
        lot.landed_cost_per_kg = payload.landed_cost_per_kg or None
    if payload.wholesale_price_per_kg is not None:
        if payload.wholesale_price_per_kg <= 0:
            lot.wholesale_price_per_kg = None
        else:
            if payload.wholesale_price_per_kg > lot.selling_price_per_kg:
                raise HTTPException(
                    status_code=400,
                    detail="Wholesale price cannot be higher than the retail price")
            wholesale_check = pricing_service.enforce_price(
                db, lot, payload.wholesale_price_per_kg, user=current_user,
                override_reason=payload.override_reason,
                old_price=lot.wholesale_price_per_kg,
                field="wholesale_price_per_kg")
            lot.wholesale_price_per_kg = payload.wholesale_price_per_kg
            lot.price_set_by, lot.price_set_at = current_user.id, datetime.now(timezone.utc)
            if wholesale_check.get("price_warning") and not (
                    price_check and price_check.get("price_warning")):
                price_check = wholesale_check
    if payload.lot_status is not None:
        if payload.lot_status not in [st.value for st in LotStatus]:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid lot_status. Use one of: {', '.join(st.value for st in LotStatus)}"
            )
        lot.lot_status = payload.lot_status
    if payload.visibility is not None:
        if payload.visibility not in ("public", "partner_only", "private", "api_shared"):
            raise HTTPException(status_code=400, detail="Invalid visibility value")
        # Making a lot visible to anyone but its owner needs a passing
        # inspection — same rule as the relist action. MarineCatch-owned
        # and contract-reserved stock is exempt (inspected on purchase).
        if payload.visibility != "private" and payload.visibility != lot.visibility:
            own = getattr(lot.ownership_type, "value", lot.ownership_type)
            if own not in ("marinecatch_owned", "contract_reserved"):
                passed = db.query(QualityInspection).filter(
                    QualityInspection.lot_id == lot.id,
                    QualityInspection.status.in_(["passed", "conditional"]),
                ).first()
                if not passed:
                    raise HTTPException(
                        status_code=400,
                        detail="This lot has no passing quality inspection on record — it cannot be made visible until it is inspected."
                    )
        lot.visibility = payload.visibility
    if payload.notes is not None:
        lot.notes = payload.notes
    if payload.weight_kg is not None and payload.weight_kg > 0:
        lot.weight_kg    = payload.weight_kg
        lot.available_kg = payload.weight_kg

    db.commit()
    db.refresh(lot)

    response = {
        "success":              True,
        "lot_number":           lot.lot_number,
        "selling_price_per_kg": lot.selling_price_per_kg,
        "weight_kg":            lot.weight_kg,
        "lot_status":           lot.lot_status,
        "message":              f"Lot {lot.lot_number} updated successfully"
    }
    if price_check and price_check.get("price_warning"):
        response["price_warning"] = price_check["price_warning"]
    return response
