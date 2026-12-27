"""
Batch record: one structured view of a lot (batch) joining sourcing,
handling, stock and sales, with stock-health evidence kept separate.

Read-only except add_temperature_reading(). Nothing here changes lot
status, visibility or inspection results.
"""
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from app.models.inventory_lot import InventoryLot
from app.models.quality_inspection import QualityInspection
from app.models.custody_event import CustodyEvent
from app.models.lot_temperature_reading import LotTemperatureReading
from app.models.order import Order
from app.models.user import User

STAGES = ("landing", "storage", "transport", "delivery", "inspection")
SOLD_STATUSES = ("paid", "confirmed", "preparing", "dispatched", "delivered", "completed")

# Advisory thresholds only. They flag a reading for a human to look at;
# they are not a food-safety determination.
CHILLED_MAX_C = 4.0
FROZEN_MAX_C = -18.0


def _val(x):
    """Enum or plain string -> lowercase string (or None)."""
    if x is None:
        return None
    return str(getattr(x, "value", x)).lower()


def _iso(d):
    if d is None:
        return None
    return d.isoformat() if hasattr(d, "isoformat") else str(d)


def add_temperature_reading(db: Session, lot: InventoryLot, temperature_c: float,
                            stage: str, user, location=None, notes=None,
                            recorded_at=None) -> LotTemperatureReading:
    if stage not in STAGES:
        raise ValueError(f"stage must be one of {', '.join(STAGES)}")
    if not (-40.0 <= float(temperature_c) <= 45.0):
        raise ValueError("temperature_c must be between -40 and 45")
    row = LotTemperatureReading(
        lot_id=lot.id,
        temperature_c=float(temperature_c),
        stage=stage,
        location=(location or None),
        recorded_by_user_id=getattr(user, "id", None),
        recorded_by_name=getattr(user, "name", None),
        source="manual",
        notes=notes or None,
    )
    if recorded_at is not None:
        row.recorded_at = recorded_at
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _catch_event(db, lot):
    try:
        from app.models.esg import CatchEvent
    except Exception:
        return None
    return (db.query(CatchEvent).filter(CatchEvent.lot_id == lot.id)
            .order_by(CatchEvent.id.desc()).first())


def _derive_handling(lot, inspection, catch_event):
    cond = _val(getattr(lot, "condition", None))
    ice_used = getattr(catch_event, "ice_used", None) if catch_event else None
    ice_ok = getattr(inspection, "ice_ratio_ok", None) if inspection else None
    if cond == "frozen":
        method, basis = "frozen", "lot condition"
    elif ice_used is True:
        method, basis = "iced", "catch record: ice used"
    elif ice_ok is True:
        method, basis = "iced", "inspection: ice ratio acceptable"
    elif cond in ("fresh", "live"):
        method, basis = "chilled/fresh (ice not recorded)", "lot condition"
    elif cond:
        method, basis = cond, "lot condition"
    else:
        method, basis = None, None
    return method, basis


def build_batch_record(db: Session, lot: InventoryLot) -> dict:
    supplier = db.query(User).filter(User.id == lot.source_user_id).first() \
        if lot.source_user_id else None
    member_id = None
    if supplier is not None:
        try:
            from app.models.compliance_profile import ComplianceProfile
            cp = db.query(ComplianceProfile).filter(
                ComplianceProfile.user_id == supplier.id).first()
            member_id = cp.member_id if cp else None
        except Exception:
            member_id = None

    inspection = (db.query(QualityInspection)
                  .filter(QualityInspection.lot_id == lot.id)
                  .order_by(QualityInspection.id.desc()).first())
    catch_event = _catch_event(db, lot)
    readings = (db.query(LotTemperatureReading)
                .filter(LotTemperatureReading.lot_id == lot.id)
                .order_by(LotTemperatureReading.recorded_at.asc(),
                          LotTemperatureReading.id.asc()).all())
    custody = (db.query(CustodyEvent).filter(CustodyEvent.lot_id == lot.id)
               .order_by(CustodyEvent.event_at.asc()).all())
    orders = (db.query(Order).filter(Order.lot_id == lot.id)
              .order_by(Order.created_at.asc()).all())

    buyers = {}
    ids = {o.buyer_id for o in orders if o.buyer_id}
    if ids:
        for u in db.query(User).filter(User.id.in_(ids)).all():
            buyers[u.id] = u

    transactions, sold_kg = [], 0.0
    for o in orders:
        st = _val(o.status)
        counted = st in SOLD_STATUSES
        if counted:
            sold_kg += float(o.quantity_kg or 0)
        b = buyers.get(o.buyer_id)
        transactions.append({
            "order_id": o.id,
            "buyer_id": o.buyer_id,
            "buyer_name": (getattr(b, "business_name", None) or getattr(b, "name", None)) if b else None,
            "quantity_kg": o.quantity_kg,
            "price_per_kg": o.price_per_kg,
            "total_kes": o.total_kes,
            "status": st,
            "counted_as_sold": counted,
            "sale_date": _iso(o.created_at),
        })

    handling_method, handling_basis = _derive_handling(lot, inspection, catch_event)

    temps = [r.temperature_c for r in readings]
    cond = _val(getattr(lot, "condition", None))
    limit = FROZEN_MAX_C if cond == "frozen" else CHILLED_MAX_C
    out_of_range = [r.id for r in readings if r.temperature_c > limit]
    temp_summary = {
        "count": len(temps),
        "min_c": min(temps) if temps else None,
        "max_c": max(temps) if temps else None,
        "latest_c": temps[-1] if temps else None,
        "advisory_limit_c": limit,
        "readings_above_limit": len(out_of_range),
        "note": "Advisory flag for review only; not a food-safety approval.",
    }

    inspection_block = None
    if inspection is not None:
        inspection_block = {
            "id": inspection.id,
            "status": _val(inspection.status),
            "grade": _val(inspection.grade),
            "disposition": _val(inspection.disposition),
            "inspector": inspection.inspector_name,
            "temperature_c": inspection.temperature_c,
            "temperature_ok": inspection.temperature_ok,
            "smell_ok": getattr(inspection, "smell_ok", None),
            "texture_ok": getattr(inspection, "texture_ok", None),
            "appearance_ok": getattr(inspection, "appearance_ok", None),
            "ice_ratio_ok": getattr(inspection, "ice_ratio_ok", None),
            "gills_ok": getattr(inspection, "gills_ok", None),
            "eyes_ok": getattr(inspection, "eyes_ok", None),
            "inspected_at": _iso(inspection.inspected_at),
        }

    catch_block = None
    if catch_event is not None:
        catch_block = {
            "fishing_ground": getattr(catch_event, "fishing_ground", None),
            "catch_method": getattr(catch_event, "catch_method", None),
            "temperature_at_landing_c": getattr(catch_event, "temperature_at_landing_celsius", None),
            "ice_used": getattr(catch_event, "ice_used", None),
            "gps_lat": getattr(catch_event, "gps_lat_catch", None),
            "gps_lng": getattr(catch_event, "gps_lng_catch", None),
        }

    photo_count = 0
    try:
        from app.models.catch_image import CatchImage, ImageStatus
        photo_count = (db.query(CatchImage)
                       .filter(CatchImage.lot_id == lot.id,
                               CatchImage.status == ImageStatus.ACTIVE).count())
    except Exception:
        photo_count = 0

    # Completeness: which traceability fields are still missing
    missing = []
    if not lot.source_user_id and not lot.source_name:
        missing.append("supplier")
    if not lot.landing_site:
        missing.append("landing_site")
    if not lot.catch_date:
        missing.append("catch_date")
    if not lot.landing_date:
        missing.append("landing_date")
    if not handling_method:
        missing.append("handling")
    if not temps and not (inspection and inspection.temperature_c is not None):
        missing.append("temperature")
    if inspection is None:
        missing.append("inspection")
    if photo_count == 0:
        missing.append("photo")
    total_checks = 8
    completeness = {
        "score_pct": round(100 * (total_checks - len(missing)) / total_checks),
        "missing": missing,
    }

    return {
        "batch": {
            "id": lot.id,
            "batch_number": lot.lot_number,
            "traceability_code": lot.traceability_code,
            "supplier_batch_ref": lot.batch_number,
            "received_at": _iso(lot.created_at),
        },
        "traceability": {
            "supplier": {
                "user_id": lot.source_user_id,
                "name": lot.source_name or (supplier.name if supplier else None),
                "role": _val(supplier.role) if supplier else None,
                "member_id": member_id,
            },
            "origin": {
                "landing_site": lot.landing_site,
                "bmu_reference": lot.bmu_reference,
                "vessel_name": lot.vessel_name,
                "gear_type": lot.gear_type,
            },
            "catch_record": catch_block,
            "product": {
                "species": lot.species,
                "product_form": lot.product_form,
                "processed_form": lot.processed_form,
                "grade": lot.grade,
                "condition": cond,
            },
            "quantity": {
                "received_kg": lot.weight_kg,
                "available_kg": lot.available_kg,
                "reserved_kg": lot.reserved_kg,
                "sold_kg": round(sold_kg, 2),
            },
            "dates": {
                "catch_date": lot.catch_date,
                "landing_date": lot.landing_date,
                "received_at": _iso(lot.created_at),
                "basis": "catch and landing dates are as declared by the supplier unless verified at inspection",
            },
            "handling": {
                "method": handling_method,
                "basis": handling_basis,
                "storage_location": lot.storage_location,
                "storage_entry_date": _iso(lot.storage_entry_date),
                "storage_exit_date": _iso(lot.storage_exit_date),
            },
            "stock": {
                "status": _val(lot.lot_status),
                "visibility": lot.visibility,
                "ownership_type": lot.ownership_type,
            },
            "transactions": transactions,
            "custody": [{
                "event_type": c.event_type, "from_party": c.from_party,
                "to_party": c.to_party, "location": c.location,
                "notes": c.condition_notes, "event_at": _iso(c.event_at),
            } for c in custody],
        },
        "stock_health": {
            "inspection": inspection_block,
            "temperature_summary": temp_summary,
            "temperature_readings": [{
                "id": r.id, "temperature_c": r.temperature_c, "stage": r.stage,
                "location": r.location, "recorded_by": r.recorded_by_name,
                "source": r.source, "notes": r.notes,
                "recorded_at": _iso(r.recorded_at),
                "above_limit": r.id in out_of_range,
            } for r in readings],
        },
        "completeness": completeness,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


CSV_COLUMNS = [
    "batch_number", "traceability_code", "supplier", "supplier_member_id",
    "landing_site", "species", "condition", "handling", "received_kg",
    "available_kg", "sold_kg", "catch_date", "landing_date", "received_at",
    "stock_status", "inspection_status", "inspection_temp_c",
    "latest_temp_c", "temp_readings", "buyers", "completeness_pct", "missing",
]


def record_to_csv_row(rec: dict) -> list:
    t = rec["traceability"]
    sh = rec["stock_health"]
    insp = sh["inspection"] or {}
    return [
        rec["batch"]["batch_number"], rec["batch"]["traceability_code"],
        t["supplier"]["name"], t["supplier"]["member_id"],
        t["origin"]["landing_site"], t["product"]["species"],
        t["product"]["condition"], t["handling"]["method"],
        t["quantity"]["received_kg"], t["quantity"]["available_kg"],
        t["quantity"]["sold_kg"], t["dates"]["catch_date"],
        t["dates"]["landing_date"], t["dates"]["received_at"],
        t["stock"]["status"], insp.get("status"), insp.get("temperature_c"),
        sh["temperature_summary"]["latest_c"], sh["temperature_summary"]["count"],
        "; ".join(sorted({x["buyer_name"] for x in t["transactions"]
                          if x["counted_as_sold"] and x["buyer_name"]})),
        rec["completeness"]["score_pct"], ",".join(rec["completeness"]["missing"]),
    ]