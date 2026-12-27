# app/api/v1/routes/organizations.py
#
# Buyer organizations and wholesale verification.
#
# An organization sees wholesale prices only when an admin approves it.
# Approval needs an eligible business type, a complete profile, and
# accepted evidence (registration proof, a trust signal, an admin call).
# Buyers only ever see their own price, so nothing here lists prices.
#
# Admin: create organizations, link users, review evidence, approve or
# suspend wholesale access, see the queue.
# Buyer (member of the organization): apply, add evidence, see status.

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.api.v1.routes.users import get_current_user
from app.models.organization import Organization, OrgType, OrgStatus
from app.models.pricing import OrgVerification
from app.models.user import User
from app.services import verification_rules as vr

router = APIRouter(prefix="/organizations", tags=["Organizations"])


# ── HELPERS ───────────────────────────────────────────────────────

def _is_admin(user):
    return str(user.role).lower() in ("admin", "userrole.admin")


def _admin(user):
    if not _is_admin(user):
        raise HTTPException(status_code=403, detail="Admin only")


def _value(v):
    return getattr(v, "value", v)


def _get_org(db, org_id):
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    return org


def _can_act_for(user, org):
    """Admins can act for any organization; a buyer only for their own."""
    return _is_admin(user) or user.organization_id == org.id


def _accepted_types(db, org_id):
    rows = (db.query(OrgVerification.evidence_type)
              .filter(OrgVerification.organization_id == org_id,
                      OrgVerification.status == "accepted").all())
    return {r[0] for r in rows}


def _checklist(db, org):
    profile = {
        "name": org.name, "address": org.address, "city": org.city,
        "county": org.county, "phone": org.primary_contact_phone,
        "email": org.primary_contact_email,
    }
    return vr.wholesale_checklist(org.org_type, profile, _accepted_types(db, org.id))


def _note(org, text):
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    org.notes = ((org.notes + "\n") if org.notes else "") + f"[{stamp}] {text}"


def _evidence_row(e):
    return {
        "id": e.id, "evidence_type": e.evidence_type,
        "evidence_ref": e.evidence_ref, "notes": e.notes, "status": e.status,
        "submitted_at": e.submitted_at, "reviewed_by": e.reviewed_by,
        "reviewed_at": e.reviewed_at,
    }


def _summary(db, org, with_detail=False):
    checklist = _checklist(db, org)
    out = {
        "id": org.id, "org_code": org.org_code, "name": org.name,
        "org_type": _value(org.org_type), "city": org.city,
        "wholesale_status": org.wholesale_status,
        "wholesale_approved_at": org.wholesale_approved_at,
        "eligible": vr.is_eligible(checklist),
        "missing": vr.missing_items(checklist),
    }
    if with_detail:
        users = db.query(User).filter(User.organization_id == org.id).all()
        evidence = (db.query(OrgVerification)
                      .filter(OrgVerification.organization_id == org.id)
                      .order_by(OrgVerification.submitted_at.desc()).all())
        out.update({
            "trading_name": org.trading_name,
            "address": org.address, "county": org.county,
            "contact_name": org.primary_contact_name,
            "contact_phone": org.primary_contact_phone,
            "contact_email": org.primary_contact_email,
            "kra_pin": org.kra_pin, "registration_number": org.registration_number,
            "notes": org.notes,
            "checklist": checklist,
            "users": [{"id": u.id, "name": u.name, "phone": u.phone,
                       "email": u.email, "buyer_type": u.buyer_type}
                      for u in users],
            "evidence": [_evidence_row(e) for e in evidence],
        })
    return out


# ── REQUEST BODIES ────────────────────────────────────────────────

class OrgCreate(BaseModel):
    name: str
    org_type: str
    trading_name: Optional[str] = None
    primary_contact_name: Optional[str] = None
    primary_contact_phone: Optional[str] = None
    primary_contact_email: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    county: Optional[str] = None
    kra_pin: Optional[str] = None
    registration_number: Optional[str] = None
    notes: Optional[str] = None


class OrgUpdate(BaseModel):
    name: Optional[str] = None
    org_type: Optional[str] = None
    trading_name: Optional[str] = None
    primary_contact_name: Optional[str] = None
    primary_contact_phone: Optional[str] = None
    primary_contact_email: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    county: Optional[str] = None
    kra_pin: Optional[str] = None
    registration_number: Optional[str] = None


class LinkUser(BaseModel):
    user_id: int


class EvidenceIn(BaseModel):
    evidence_type: str
    evidence_ref: Optional[str] = None
    notes: Optional[str] = None
    accept_now: bool = False      # admin only: record it already accepted


class ReviewIn(BaseModel):
    decision: str                 # accepted | rejected
    notes: Optional[str] = None


class ApproveIn(BaseModel):
    force: bool = False           # approve despite gaps, admin only
    reason: Optional[str] = None  # required when force is true


class SuspendIn(BaseModel):
    reason: str


# ── STATIC ROUTES (before /{org_id}) ──────────────────────────────

@router.get("/wholesale-queue")
def wholesale_queue(
    status: str = Query("applied", pattern="^(none|applied|approved|suspended|all)$"),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Admin queue: organizations by wholesale status, with what is missing."""
    _admin(current_user)
    q = db.query(Organization)
    if status != "all":
        q = q.filter(Organization.wholesale_status == status)
    orgs = q.order_by(Organization.created_at.desc()).all()
    return {"count": len(orgs), "organizations": [_summary(db, o) for o in orgs]}


@router.get("/me")
def my_organization(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """The signed-in buyer's own organization and wholesale status."""
    if not current_user.organization_id:
        return {"organization": None, "wholesale_status": "none"}
    org = _get_org(db, current_user.organization_id)
    return {"organization": _summary(db, org, with_detail=False),
            "wholesale_status": org.wholesale_status,
            "checklist": _checklist(db, org)}


@router.get("/")
def list_organizations(
    q: Optional[str] = Query(None),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _admin(current_user)
    query = db.query(Organization)
    if q:
        query = query.filter(Organization.name.ilike(f"%{q}%"))
    orgs = query.order_by(Organization.name).limit(200).all()
    return {"count": len(orgs), "organizations": [_summary(db, o) for o in orgs]}


@router.post("/", status_code=201)
def create_organization(
    payload: OrgCreate,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _admin(current_user)
    if payload.org_type not in [t.value for t in OrgType]:
        raise HTTPException(
            status_code=400,
            detail="Invalid org_type. Use one of: " + ", ".join(t.value for t in OrgType))
    prefix = vr.org_code_prefix(payload.name)
    count = db.query(Organization).filter(
        Organization.org_code.like(f"ORG-{prefix}-%")).count()
    org = Organization(
        org_code=f"ORG-{prefix}-{count + 1:03d}",
        name=payload.name.strip(),
        org_type=payload.org_type,
        org_status=OrgStatus.PENDING,
        trading_name=payload.trading_name,
        primary_contact_name=payload.primary_contact_name,
        primary_contact_phone=payload.primary_contact_phone,
        primary_contact_email=payload.primary_contact_email,
        address=payload.address, city=payload.city, county=payload.county,
        kra_pin=payload.kra_pin, registration_number=payload.registration_number,
        notes=payload.notes, owner_user_id=None,
    )
    db.add(org)
    db.commit()
    db.refresh(org)
    return _summary(db, org, with_detail=True)


# ── ONE ORGANIZATION ──────────────────────────────────────────────

@router.get("/{org_id}")
def get_organization(
    org_id: int,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = _get_org(db, org_id)
    if not _can_act_for(current_user, org):
        raise HTTPException(status_code=403, detail="Not your organization")
    return _summary(db, org, with_detail=True)


@router.patch("/{org_id}")
def update_organization(
    org_id: int,
    payload: OrgUpdate,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _admin(current_user)
    org = _get_org(db, org_id)
    data = payload.model_dump(exclude_unset=True)
    if "org_type" in data and data["org_type"] not in [t.value for t in OrgType]:
        raise HTTPException(status_code=400, detail="Invalid org_type")
    for key, value in data.items():
        setattr(org, key, value)
    db.commit()
    db.refresh(org)
    return _summary(db, org, with_detail=True)


@router.post("/{org_id}/users")
def link_user(
    org_id: int,
    payload: LinkUser,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Admin: put a user under this organization."""
    _admin(current_user)
    org = _get_org(db, org_id)
    user = db.query(User).filter(User.id == payload.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.organization_id and user.organization_id != org.id:
        raise HTTPException(
            status_code=400,
            detail=f"User already belongs to organization {user.organization_id}. Unlink first.")
    user.organization_id = org.id
    if not org.owner_user_id:
        org.owner_user_id = user.id
    db.commit()
    return _summary(db, org, with_detail=True)


@router.delete("/{org_id}/users/{user_id}")
def unlink_user(
    org_id: int,
    user_id: int,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _admin(current_user)
    org = _get_org(db, org_id)
    user = db.query(User).filter(User.id == user_id,
                                 User.organization_id == org.id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User is not in this organization")
    user.organization_id = None
    if org.owner_user_id == user.id:
        org.owner_user_id = None
    db.commit()
    return _summary(db, org, with_detail=True)


# ── EVIDENCE ──────────────────────────────────────────────────────

@router.post("/{org_id}/evidence", status_code=201)
def add_evidence(
    org_id: int,
    payload: EvidenceIn,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = _get_org(db, org_id)
    if not _can_act_for(current_user, org):
        raise HTTPException(status_code=403, detail="Not your organization")
    if payload.evidence_type not in vr.EVIDENCE_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Invalid evidence_type. Use one of: " + ", ".join(vr.EVIDENCE_TYPES))
    if payload.evidence_type == "admin_call" and not _is_admin(current_user):
        raise HTTPException(
            status_code=403, detail="Only an admin can record the admin call")
    row = OrgVerification(
        organization_id=org.id, evidence_type=payload.evidence_type,
        evidence_ref=payload.evidence_ref, notes=payload.notes)
    if payload.accept_now and _is_admin(current_user):
        row.status = "accepted"
        row.reviewed_by = current_user.id
        row.reviewed_at = datetime.now(timezone.utc)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _evidence_row(row)


@router.post("/evidence/{evidence_id}/review")
def review_evidence(
    evidence_id: int,
    payload: ReviewIn,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _admin(current_user)
    if payload.decision not in ("accepted", "rejected"):
        raise HTTPException(status_code=400, detail="decision must be accepted or rejected")
    row = db.query(OrgVerification).filter(OrgVerification.id == evidence_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Evidence not found")
    row.status = payload.decision
    row.reviewed_by = current_user.id
    row.reviewed_at = datetime.now(timezone.utc)
    if payload.notes:
        row.notes = ((row.notes + " | ") if row.notes else "") + payload.notes
    db.commit()
    db.refresh(row)
    return _evidence_row(row)


# ── WHOLESALE STATUS ──────────────────────────────────────────────

@router.post("/{org_id}/wholesale/apply")
def apply_for_wholesale(
    org_id: int,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = _get_org(db, org_id)
    if not _can_act_for(current_user, org):
        raise HTTPException(status_code=403, detail="Not your organization")
    if org.wholesale_status == "approved":
        raise HTTPException(status_code=400, detail="Already approved for wholesale")
    if org.wholesale_status == "suspended" and not _is_admin(current_user):
        raise HTTPException(
            status_code=400,
            detail="Wholesale access is suspended. Contact MarineCatch.")
    org.wholesale_status = "applied"
    _note(org, f"Applied for wholesale (by user {current_user.id})")
    db.commit()
    return _summary(db, org, with_detail=True)


@router.post("/{org_id}/wholesale/approve")
def approve_wholesale(
    org_id: int,
    payload: ApproveIn,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Approve wholesale pricing. Refused while the checklist has gaps,
    unless an admin sets force=true and gives a reason (logged on the
    organization).
    """
    _admin(current_user)
    org = _get_org(db, org_id)
    checklist = _checklist(db, org)
    missing = vr.missing_items(checklist)
    forced = False
    if missing:
        reason = (payload.reason or "").strip()
        if not (payload.force and reason):
            raise HTTPException(
                status_code=400,
                detail="Not ready for wholesale. Missing: " + "; ".join(missing)
                       + ". To approve anyway, send force=true with a reason.")
        forced = True
    now = datetime.now(timezone.utc)
    org.wholesale_status = "approved"
    org.wholesale_approved_by = current_user.id
    org.wholesale_approved_at = now
    org.is_verified = True
    org.verification_date = now
    org.org_status = OrgStatus.VERIFIED
    if forced:
        _note(org, f"Wholesale approved by user {current_user.id} WITH GAPS "
                   f"({'; '.join(missing)}). Reason: {payload.reason.strip()}")
    else:
        _note(org, f"Wholesale approved by user {current_user.id}")
    db.commit()
    return _summary(db, org, with_detail=True)


@router.post("/{org_id}/wholesale/suspend")
def suspend_wholesale(
    org_id: int,
    payload: SuspendIn,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """The buyer goes straight back to retail prices."""
    _admin(current_user)
    org = _get_org(db, org_id)
    org.wholesale_status = "suspended"
    _note(org, f"Wholesale suspended by user {current_user.id}: {payload.reason}")
    db.commit()
    return _summary(db, org, with_detail=True)