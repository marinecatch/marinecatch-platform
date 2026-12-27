"""
Batch-level traceability and stock-health records.

  POST /traceability/lots/{lot_id}/temperature   record a temperature reading
  GET  /traceability/lots/{lot_id}/batch-record  one structured batch record
  GET  /traceability/batch-records               admin list, ?format=csv to export
"""
import csv
import io
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.api.v1.routes.users import get_current_user
from app.models.inventory_lot import InventoryLot
from app.services import batch_record_service as svc

router = APIRouter(prefix="/traceability", tags=["Traceability"])


def _is_admin(user) -> bool:
    return "admin" in str(getattr(user, "role", "")).lower()


class TemperatureIn(BaseModel):
    temperature_c: float = Field(..., ge=-40, le=45)
    stage: str = "storage"
    location: Optional[str] = Field(None, max_length=150)
    notes: Optional[str] = Field(None, max_length=500)
    recorded_at: Optional[datetime] = None


def _get_lot_or_404(db, lot_id):
    lot = db.query(InventoryLot).filter(InventoryLot.id == lot_id).first()
    if not lot:
        raise HTTPException(404, "Batch not found")
    return lot


def _can_access(user, lot) -> bool:
    return _is_admin(user) or (lot.source_user_id is not None and lot.source_user_id == user.id)


@router.post("/lots/{lot_id}/temperature")
def record_temperature(lot_id: int, body: TemperatureIn,
                       db: Session = Depends(get_db),
                       current_user=Depends(get_current_user)):
    lot = _get_lot_or_404(db, lot_id)
    if not _can_access(current_user, lot):
        raise HTTPException(403, "Only an admin or the batch's supplier can record temperatures")
    try:
        row = svc.add_temperature_reading(
            db, lot, body.temperature_c, body.stage, current_user,
            location=body.location, notes=body.notes, recorded_at=body.recorded_at)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"id": row.id, "lot_id": lot.id, "temperature_c": row.temperature_c,
            "stage": row.stage, "recorded_at": row.recorded_at.isoformat() if row.recorded_at else None}


@router.get("/lots/{lot_id}/batch-record")
def get_batch_record(lot_id: int, db: Session = Depends(get_db),
                     current_user=Depends(get_current_user)):
    lot = _get_lot_or_404(db, lot_id)
    if not _can_access(current_user, lot):
        raise HTTPException(403, "Not allowed to view this batch record")
    return svc.build_batch_record(db, lot)


@router.get("/batch-records")
def list_batch_records(
    species: Optional[str] = None,
    landing_site: Optional[str] = None,
    lot_status: Optional[str] = None,
    limit: int = Query(200, ge=1, le=1000),
    format: str = Query("json", pattern="^(json|csv)$"),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    if not _is_admin(current_user):
        raise HTTPException(403, "Admin only")
    q = db.query(InventoryLot)
    if species:
        q = q.filter(InventoryLot.species.ilike(f"%{species}%"))
    if landing_site:
        q = q.filter(InventoryLot.landing_site.ilike(f"%{landing_site}%"))
    lots = q.order_by(InventoryLot.id.desc()).limit(limit).all()
    records = [svc.build_batch_record(db, l) for l in lots]
    if lot_status:
        records = [r for r in records
                   if (r["traceability"]["stock"]["status"] or "") == lot_status.lower()]

    if format == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(svc.CSV_COLUMNS)
        for r in records:
            w.writerow(svc.record_to_csv_row(r))
        buf.seek(0)
        return StreamingResponse(
            iter([buf.getvalue()]), media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=marinecatch-batch-records.csv"})
    return {"count": len(records), "records": records}