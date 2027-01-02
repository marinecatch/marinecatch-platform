# app/services/catch_draft_service.py
#
# Manages the catch submission workflow.
# Fisher submits → draft created → inspection → InventoryLot

from sqlalchemy.orm import Session
from datetime import datetime, timezone
from typing import Optional

from app.models.catch_draft import CatchDraft, CatchDraftStatus
from app.models.inventory_lot import InventoryLot, LotStatus, OwnershipType
from app.models.user import User
from app.models.compliance_profile import ComplianceProfile
from app.models.quality_inspection import QualityInspection


def generate_draft_reference(db: Session) -> str:
    from app.services.number_service import next_sequence

    today = datetime.now(timezone.utc).strftime("%Y%m%d")

    # Atomic counter; skip any reference already used today (drafts made
    # before the counter existed were numbered by counting rows).
    for _ in range(100):
        seq = next_sequence(db, f"DRAFT-{today}")
        candidate = f"MC-DRAFT-{today}-{seq:04d}"
        taken = db.query(CatchDraft.id).filter(
            CatchDraft.reference_number == candidate
        ).first()
        if not taken:
            return candidate

    raise RuntimeError("Could not allocate a unique draft reference")


def create_catch_draft(
    db:           Session,
    fisher_id:    int,
    species:      str,
    weight_kg:    float,
    landing_site: str,
    channel:      str = "whatsapp",
) -> CatchDraft:
    """
    Create a catch draft after fisher submits species, weight, site.
    Status = awaiting_price until fisher provides asking price.
    """
    fisher = db.query(User).filter(User.id == fisher_id).first()

    # Get member ID from compliance profile
    profile = db.query(ComplianceProfile).filter(
        ComplianceProfile.user_id == fisher_id
    ).first()

    draft = CatchDraft(
        reference_number   = generate_draft_reference(db),
        fisher_id          = fisher_id,
        fisher_name        = fisher.name if fisher else None,
        fisher_phone       = fisher.phone if fisher else None,
        member_id          = profile.member_id if profile else None,
        species            = species,
        weight_kg          = weight_kg,
        landing_site       = landing_site,
        catch_date         = datetime.now(timezone.utc),
        submission_channel = channel,
        status             = CatchDraftStatus.AWAITING_PRICE,
        created_at         = datetime.now(timezone.utc),
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return draft


def set_asking_price(
    db:                  Session,
    draft_id:            int,
    asking_price_per_kg: float,
) -> CatchDraft:
    """
    Fisher provides their asking price.
    Draft moves to submitted status.
    """
    draft = db.query(CatchDraft).filter(CatchDraft.id == draft_id).first()
    if not draft:
        raise ValueError(f"Draft {draft_id} not found")

    draft.asking_price_per_kg = asking_price_per_kg
    draft.status              = CatchDraftStatus.SUBMITTED
    draft.submitted_at        = datetime.now(timezone.utc)
    db.commit()
    db.refresh(draft)
    return draft


def get_pending_draft_for_fisher(
    db: Session, fisher_id: int
) -> Optional[CatchDraft]:
    """
    Get the most recent draft awaiting price from a fisher.
    Used during WhatsApp conversation to match price response
    to the correct pending draft.
    """
    return db.query(CatchDraft).filter(
        CatchDraft.fisher_id == fisher_id,
        CatchDraft.status == CatchDraftStatus.AWAITING_PRICE,
    ).order_by(CatchDraft.created_at.desc()).first()


def get_latest_open_draft_for_fisher(
    db: Session, fisher_id: int
) -> Optional[CatchDraft]:
    """
    Get the fisher's most recent not-yet-decided draft — any stage
    before acceptance or rejection. Used to attach a WhatsApp photo
    sent after "CATCH ..." to the right draft, however far along it
    is (still pricing it, already submitted, or mid-inspection).
    """
    return db.query(CatchDraft).filter(
        CatchDraft.fisher_id == fisher_id,
        CatchDraft.status.in_([
            CatchDraftStatus.AWAITING_PRICE,
            CatchDraftStatus.SUBMITTED,
            CatchDraftStatus.UNDER_INSPECTION,
        ]),
    ).order_by(CatchDraft.created_at.desc()).first()


def accept_draft_and_create_lot(
    db:                   Session,
    draft_id:             int,
    selling_price_per_kg: float,
    notes:                Optional[str] = None,
) -> InventoryLot:
    """
    Create the marketplace lot for a catch draft. Refuses to proceed
    unless a passed (or conditional) QualityInspection exists for it.
    """
    draft = db.query(CatchDraft).filter(CatchDraft.id == draft_id).first()
    if not draft:
        raise ValueError(f"Draft {draft_id} not found")
    if draft.status != CatchDraftStatus.SUBMITTED:
        raise ValueError(
            f"Draft {draft.reference_number} is '{draft.status}'; "
            f"only submitted drafts can be accepted"
        )
    if selling_price_per_kg <= 0:
        raise ValueError("Selling price must be greater than zero")

    inspection = db.query(QualityInspection).filter(
        QualityInspection.draft_id == draft_id
    ).first()
    if not inspection:
        raise ValueError("No quality inspection on record for this draft")

    insp_status = getattr(inspection.status, "value", inspection.status)
    if insp_status not in ("passed", "conditional"):
        raise ValueError(f"Inspection status is '{insp_status}'; no lot can be created")

    grade  = getattr(inspection.grade, "value", inspection.grade)
    weight = inspection.verified_weight_kg or draft.weight_kg

    from app.services.inventory_service import generate_lot_number
    lot_number = generate_lot_number(db, draft.landing_site, "marketplace")

    lot = InventoryLot(
        lot_number           = lot_number,
        traceability_code    = f"MC-TRACE-{lot_number}",
        species              = draft.species,
        weight_kg            = weight,
        available_kg         = weight,
        reserved_kg          = 0.0,
        landing_site         = draft.landing_site,
        catch_date           = draft.catch_date.date() if draft.catch_date else None,
        source_user_id       = draft.fisher_id,
        source_name          = draft.fisher_name,
        ownership_type       = OwnershipType.MARKETPLACE,
        lot_status           = LotStatus.AVAILABLE,
        visibility           = "public",
        selling_price_per_kg = selling_price_per_kg,
        asking_price_per_kg  = draft.asking_price_per_kg,
        price_set_at         = datetime.now(timezone.utc),
        grade                = grade,
        notes                = (f"From draft {draft.reference_number}. "
                                f"Fisher asking: KES {draft.asking_price_per_kg}/kg. "
                                f"Inspection conditions: {inspection.conditions or 'none'}. "
                                f"{notes or ''}"),
    )
    db.add(lot)
    db.flush()

    inspection.lot_id = lot.id
    draft.status                   = CatchDraftStatus.ACCEPTED
    draft.quality_grade            = grade
    draft.inspected_by             = inspection.inspector_name
    draft.inspected_at             = inspection.inspected_at
    draft.accepted_at              = datetime.now(timezone.utc)
    draft.created_inventory_lot_id = lot.id

    # Photo continuity: the draft's photos follow the catch into the
    # marketplace without being copied. draft_id stays for provenance.
    from app.models.catch_image import CatchImage
    db.query(CatchImage).filter(CatchImage.draft_id == draft.id).update(
        {CatchImage.lot_id: lot.id}
    )

    db.commit()
    db.refresh(lot)
    return lot

def reject_draft(
    db:               Session,
    draft_id:         int,
    rejection_reason: str,
    inspected_by:     str,
) -> CatchDraft:
    """
    Reject a catch draft after quality inspection.
    No InventoryLot is created.
    Draft remains permanently for audit trail.
    """
    draft = db.query(CatchDraft).filter(CatchDraft.id == draft_id).first()
    if not draft:
        raise ValueError(f"Draft {draft_id} not found")

    draft.status           = CatchDraftStatus.REJECTED
    draft.rejection_reason = rejection_reason
    draft.inspected_by     = inspected_by
    draft.inspected_at     = datetime.now(timezone.utc)
    db.commit()
    db.refresh(draft)
    return draft


def get_drafts_for_fisher(
    db: Session, fisher_id: int, limit: int = 10
) -> list:
    """Get recent catch drafts for a fisher."""
    return db.query(CatchDraft).filter(
        CatchDraft.fisher_id == fisher_id
    ).order_by(CatchDraft.created_at.desc()).limit(limit).all()