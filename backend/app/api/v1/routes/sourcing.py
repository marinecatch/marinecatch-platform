# app/api/v1/routes/sourcing.py
#
# Admin view of buyer requests that arrive through WhatsApp: fish we do not
# list, delivery questions we could not quote, and requests for a person.

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.api.v1.routes.users import get_current_user
from app.models.sourcing_request import SourcingRequest
from app.services.sourcing_service import STATUSES, LOST_REASONS, KINDS

router = APIRouter(prefix="/sourcing-requests", tags=["Sourcing requests"])


def _admin(user):
    if str(user.role).lower() not in ("admin", "userrole.admin"):
        raise HTTPException(status_code=403, detail="Admin only")


def _row(r: SourcingRequest) -> dict:
    return {
        "id": r.id, "kind": r.kind, "phone_number": r.phone_number,
        "species_key": r.species_key, "species_text": r.species_text,
        "product_form": r.product_form,
        "quantity_kg": float(r.quantity_kg) if r.quantity_kg is not None else None,
        "town": r.town, "needed_by_text": r.needed_by_text,
        "customer_type": r.customer_type, "raw_text": r.raw_text,
        "notes": r.notes, "status": r.status, "lost_reason": r.lost_reason,
        "ad_source_id": r.ad_source_id,
        "created_at": r.created_at, "updated_at": r.updated_at,
    }


@router.post("/digest/send")
async def send_digest_now(
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Send the overnight digest right now, for testing the WhatsApp template.
    Lists requests from yesterday 8pm to today 6am (Nairobi time), does not
    mark the day as sent, and returns how many staff messages went out.
    """
    _admin(current_user)
    from datetime import datetime, timezone
    from app.config import settings
    from app.services import staff_digest
    from app.services.whatsapp_service import send_template
    sent = await staff_digest.run_if_due(
        staff_digest.DbRepo(db), datetime.now(timezone.utc), send_template,
        settings.STAFF_ALERT_PHONES, settings.WHATSAPP_DIGEST_TEMPLATE,
        settings.WHATSAPP_ALERT_TEMPLATE_LANG, force=True)
    return {"staff_messages_sent": sent}


@router.get("")
def list_requests(
    status: Optional[str] = Query(None),
    kind: Optional[str] = Query(None),
    limit: int = Query(200, ge=1, le=500),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _admin(current_user)
    q = db.query(SourcingRequest)
    if status:
        q = q.filter(SourcingRequest.status == status)
    if kind:
        q = q.filter(SourcingRequest.kind == kind)
    rows = q.order_by(SourcingRequest.id.desc()).limit(limit).all()
    return {"total": len(rows), "requests": [_row(r) for r in rows],
            "statuses": list(STATUSES), "lost_reasons": list(LOST_REASONS),
            "kinds": list(KINDS)}


@router.get("/summary")
def summary(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    """People asking, by species and by town (sourcing requests only)."""
    _admin(current_user)
    base = db.query(SourcingRequest).filter(SourcingRequest.kind == "sourcing")

    def grouped(col):
        rows = (base.with_entities(
                    col.label("k"),
                    func.count(func.distinct(SourcingRequest.phone_number)).label("people"),
                    func.coalesce(func.sum(SourcingRequest.quantity_kg), 0).label("kg"))
                .filter(col.isnot(None))
                .group_by(col)
                .order_by(func.count(func.distinct(SourcingRequest.phone_number)).desc())
                .limit(15).all())
        return [{"name": r.k, "people": r.people, "requested_kg": float(r.kg)} for r in rows]

    by_status = dict(db.query(SourcingRequest.status, func.count(SourcingRequest.id))
                       .group_by(SourcingRequest.status).all())
    return {
        "open": by_status.get("new", 0) + by_status.get("in_progress", 0),
        "by_status": by_status,
        "by_species": grouped(SourcingRequest.species_key),
        "by_town": grouped(SourcingRequest.town),
    }


class RequestUpdate(BaseModel):
    status: Optional[str] = None
    lost_reason: Optional[str] = None
    note: Optional[str] = None


@router.patch("/{request_id}")
def update_request(request_id: int, body: RequestUpdate,
                   current_user=Depends(get_current_user),
                   db: Session = Depends(get_db)):
    _admin(current_user)
    r = db.query(SourcingRequest).filter(SourcingRequest.id == request_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Request not found")
    if body.status is not None:
        if body.status not in STATUSES:
            raise HTTPException(status_code=400, detail=f"Status must be one of {', '.join(STATUSES)}")
        if body.status == "lost" and body.lost_reason not in LOST_REASONS:
            raise HTTPException(status_code=400,
                                detail=f"A lost request needs a reason: {', '.join(LOST_REASONS)}")
        r.status = body.status
        r.lost_reason = body.lost_reason if body.status == "lost" else None
    if body.note:
        from datetime import datetime, timezone
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
        who = getattr(current_user, "name", None) or "team"
        r.notes = ((r.notes + "\n") if r.notes else "") + f"[{stamp}] {who}: {body.note[:500]}"
    db.commit()
    db.refresh(r)
    return {"success": True, "request": _row(r)}
