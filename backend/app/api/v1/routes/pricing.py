# app/api/v1/routes/pricing.py
#
# Admin: view and edit the pricing settings (policy rows, product rules,
# standard lane cost). Which fee rule is live (PRICING_FEE_MODEL) and the
# floor mode (PRICING_ENFORCEMENT) are environment settings; they are
# shown here but changed in /home/ubuntu/.env.

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import settings
from app.database.connection import get_db
from app.api.v1.routes.users import get_current_user
from app.models.pricing import (
    PricingPolicy, ProductRule, CostLane, PaymentFeeTariff, ProcessingDefault,
)
from app.services import pricing_service
from app.services.pricing_admin_rules import validate_policy_update

router = APIRouter(prefix="/pricing", tags=["Pricing settings"])


def _admin(user):
    if str(user.role).lower() not in ("admin", "userrole.admin"):
        raise HTTPException(status_code=403, detail="Admin only")


def _num(v):
    return float(v) if isinstance(v, Decimal) else v


def _policy_row(p):
    return {
        "id": p.id, "mode": p.mode, "price_tier": p.price_tier,
        "target_margin": _num(p.target_margin), "floor_margin": _num(p.floor_margin),
        "min_contribution_per_kg_kes": _num(p.min_contribution_per_kg_kes),
        "seller_commission": _num(p.seller_commission), "buyer_fee": _num(p.buyer_fee),
        "min_fee_per_order_kes": _num(p.min_fee_per_order_kes),
        "min_basket_kes": _num(p.min_basket_kes),
        "loss_allowance_pct": _num(p.loss_allowance_pct),
        "storage_days_default": p.storage_days_default,
        "notes": p.notes, "updated_at": p.updated_at,
    }


def _rule_row(r):
    return {
        "id": r.id, "species": r.species, "product_form": r.product_form,
        "selling_unit": r.selling_unit, "min_wholesale_qty": _num(r.min_wholesale_qty),
        "is_active": r.is_active, "notes": r.notes,
    }


def _lane_row(l):
    return {
        "id": l.id, "code": l.code, "label": l.label,
        "standard_cost_per_kg": _num(l.standard_cost_per_kg),
        "basis_load_kg": _num(l.basis_load_kg), "is_active": l.is_active,
        "notes": l.notes,
    }


def _stamp_note(row, user, text):
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    row.notes = ((row.notes + "\n") if row.notes else "") + f"[{stamp}] user {user.id}: {text}"


class PolicyUpdate(BaseModel):
    target_margin: Optional[float] = None
    floor_margin: Optional[float] = None
    min_contribution_per_kg_kes: Optional[float] = None
    loss_allowance_pct: Optional[float] = None
    storage_days_default: Optional[int] = None
    min_basket_kes: Optional[float] = None
    seller_commission: Optional[float] = None
    buyer_fee: Optional[float] = None
    min_fee_per_order_kes: Optional[float] = None


class RuleIn(BaseModel):
    species: str = "*"
    product_form: str = "*"
    selling_unit: str = "kg"
    min_wholesale_qty: float
    notes: Optional[str] = None


class RuleUpdate(BaseModel):
    min_wholesale_qty: Optional[float] = None
    is_active: Optional[bool] = None
    notes: Optional[str] = None


class LaneUpdate(BaseModel):
    standard_cost_per_kg: Optional[float] = None
    basis_load_kg: Optional[float] = None
    label: Optional[str] = None


@router.get("/settings")
def get_pricing_settings(current_user=Depends(get_current_user),
                         db: Session = Depends(get_db)):
    _admin(current_user)
    policies = db.query(PricingPolicy).order_by(
        PricingPolicy.mode, PricingPolicy.price_tier).all()
    rules = db.query(ProductRule).order_by(ProductRule.species, ProductRule.product_form).all()
    lanes = db.query(CostLane).order_by(CostLane.code).all()
    return {
        "live": {
            "fee_model": (settings.PRICING_FEE_MODEL or "legacy").lower(),
            "enforcement": pricing_service.enforcement_mode(),
            "note": "These two are set in the server .env file, not here.",
        },
        "policies": [_policy_row(p) for p in policies],
        "product_rules": [_rule_row(r) for r in rules],
        "lanes": [_lane_row(l) for l in lanes],
        "processing_defaults": [
            _processing_row(r) for r in db.query(ProcessingDefault).order_by(
                ProcessingDefault.species, ProcessingDefault.product_form).all()],
        "payment_fee_tariff_rows": db.query(PaymentFeeTariff).count(),
    }


@router.put("/policy/{policy_id}")
def update_policy(policy_id: int, payload: PolicyUpdate,
                  current_user=Depends(get_current_user),
                  db: Session = Depends(get_db)):
    _admin(current_user)
    row = db.query(PricingPolicy).filter(PricingPolicy.id == policy_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Policy not found")
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="Nothing to change")
    try:
        clean = validate_policy_update(row.mode, _policy_row(row), changes)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    summary = []
    for field, value in clean.items():
        summary.append(f"{field} {getattr(row, field)} -> {value}")
        setattr(row, field, value)
    row.updated_by = current_user.id
    _stamp_note(row, current_user, "; ".join(summary))
    db.commit()
    db.refresh(row)
    return _policy_row(row)


@router.post("/product-rules", status_code=201)
def create_product_rule(payload: RuleIn, current_user=Depends(get_current_user),
                        db: Session = Depends(get_db)):
    _admin(current_user)
    if payload.min_wholesale_qty <= 0:
        raise HTTPException(status_code=400, detail="min_wholesale_qty must be above 0")
    species = (payload.species or "*").strip().lower() or "*"
    form = (payload.product_form or "*").strip().lower() or "*"
    exists = db.query(ProductRule).filter(
        ProductRule.species == species, ProductRule.product_form == form).first()
    if exists:
        raise HTTPException(status_code=400,
                            detail="A rule for that species and form already exists. Edit it instead.")
    row = ProductRule(species=species, product_form=form,
                      selling_unit=payload.selling_unit,
                      min_wholesale_qty=payload.min_wholesale_qty, notes=payload.notes)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _rule_row(row)


@router.put("/product-rules/{rule_id}")
def update_product_rule(rule_id: int, payload: RuleUpdate,
                        current_user=Depends(get_current_user),
                        db: Session = Depends(get_db)):
    _admin(current_user)
    row = db.query(ProductRule).filter(ProductRule.id == rule_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Rule not found")
    data = payload.model_dump(exclude_unset=True)
    if "min_wholesale_qty" in data:
        if data["min_wholesale_qty"] is None or data["min_wholesale_qty"] <= 0:
            raise HTTPException(status_code=400, detail="min_wholesale_qty must be above 0")
    if data.get("is_active") is False and row.species == "*" and row.product_form == "*":
        raise HTTPException(
            status_code=400,
            detail="The default rule (all species, all forms) cannot be switched off")
    for k, v in data.items():
        setattr(row, k, v)
    db.commit()
    db.refresh(row)
    return _rule_row(row)


@router.put("/lanes/{lane_id}")
def update_lane(lane_id: int, payload: LaneUpdate,
                current_user=Depends(get_current_user),
                db: Session = Depends(get_db)):
    _admin(current_user)
    row = db.query(CostLane).filter(CostLane.id == lane_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Lane not found")
    data = payload.model_dump(exclude_unset=True)
    if "standard_cost_per_kg" in data and (data["standard_cost_per_kg"] is None
                                           or data["standard_cost_per_kg"] < 0):
        raise HTTPException(status_code=400, detail="standard_cost_per_kg cannot be negative")
    summary = []
    for k, v in data.items():
        summary.append(f"{k} {getattr(row, k)} -> {v}")
        setattr(row, k, v)
    _stamp_note(row, current_user, "; ".join(summary))
    db.commit()
    db.refresh(row)
    return _lane_row(row)

# ── PROCESSING DEFAULTS (yield and cost per species and form) ─────

def _processing_row(r):
    return {"id": r.id, "species": r.species, "product_form": r.product_form,
            "yield_pct": _num(r.yield_pct),
            "cost_per_input_kg_kes": _num(r.cost_per_input_kg_kes),
            "is_active": r.is_active, "notes": r.notes}


class ProcessingIn(BaseModel):
    species: str = "*"
    product_form: str
    yield_pct: float
    cost_per_input_kg_kes: float = 0
    notes: Optional[str] = None


class ProcessingUpdateIn(BaseModel):
    yield_pct: Optional[float] = None
    cost_per_input_kg_kes: Optional[float] = None
    is_active: Optional[bool] = None
    notes: Optional[str] = None


def _check_processing(yield_pct, cost):
    if yield_pct is not None and not (0 < yield_pct <= 1):
        raise HTTPException(status_code=400,
                            detail="Yield must be between 0 and 1 (0.50 means half the weight is left)")
    if cost is not None and cost < 0:
        raise HTTPException(status_code=400, detail="Cost cannot be negative")


@router.post("/processing-defaults", status_code=201)
def create_processing_default(payload: ProcessingIn, current_user=Depends(get_current_user),
                              db: Session = Depends(get_db)):
    _admin(current_user)
    _check_processing(payload.yield_pct, payload.cost_per_input_kg_kes)
    from app.services.product_forms import LABELS
    form = payload.product_form.strip().lower()
    if form not in LABELS:
        raise HTTPException(status_code=400, detail="Unknown product form")
    species = (payload.species or "*").strip().lower() or "*"
    if db.query(ProcessingDefault).filter(ProcessingDefault.species == species,
                                          ProcessingDefault.product_form == form).first():
        raise HTTPException(status_code=400,
                            detail="That species and form already has a row. Edit it instead.")
    row = ProcessingDefault(species=species, product_form=form, yield_pct=payload.yield_pct,
                            cost_per_input_kg_kes=payload.cost_per_input_kg_kes,
                            notes=payload.notes)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _processing_row(row)


@router.put("/processing-defaults/{row_id}")
def update_processing_default(row_id: int, payload: ProcessingUpdateIn,
                              current_user=Depends(get_current_user),
                              db: Session = Depends(get_db)):
    _admin(current_user)
    row = db.query(ProcessingDefault).filter(ProcessingDefault.id == row_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Row not found")
    data = payload.model_dump(exclude_unset=True)
    _check_processing(data.get("yield_pct"), data.get("cost_per_input_kg_kes"))
    for k, v in data.items():
        setattr(row, k, v)
    db.commit()
    db.refresh(row)
    return _processing_row(row)
