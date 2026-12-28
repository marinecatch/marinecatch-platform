"""
Saving and updating buyer requests that arrive through WhatsApp.

Rules:
  - One open sourcing request per person per species per day. A repeat
    updates it, so counts are people, not messages.
  - A short follow-up message that carries details (kg, town, date, form)
    is added to the person's latest open request from the last 24 hours.
  - Nothing here promises stock, price or delivery time.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.services.buyer_faq import Analysis

OPEN_STATUSES = ("new", "in_progress")
STATUSES = ("new", "in_progress", "quoted", "won", "lost")
LOST_REASONS = ("no_stock", "price", "delivery_time", "delivery_area",
                "not_serious", "other")
KINDS = ("sourcing", "delivery_query", "human_request")


def clean_phone(phone: str) -> str:
    p = (phone or "").replace("+", "").replace(" ", "")
    return "254" + p[1:] if p.startswith("0") else p


def _now():
    return datetime.now(timezone.utc)


def latest_ad_source(db, phone: str):
    """The advert this person's chat started from, if any."""
    from app.models.whatsapp_message import WhatsAppMessage
    row = (db.query(WhatsAppMessage.ad_source_id)
             .filter(WhatsAppMessage.phone_number == clean_phone(phone),
                     WhatsAppMessage.ad_source_id.isnot(None))
             .order_by(WhatsAppMessage.id.desc()).first())
    return row[0] if row else None


def _apply(req, a: Analysis, raw_text: str, first: bool):
    """Fill gaps from an analysis; never overwrite something already known."""
    if a.species_text and not req.species_text:
        req.species_text = a.species_text[:100]
    if a.species_key and not req.species_key:
        req.species_key = a.species_key
    if a.quantity_kg and not req.quantity_kg:
        req.quantity_kg = Decimal(str(a.quantity_kg))
    if a.town and not req.town:
        req.town = a.town
    if a.needed_by and not req.needed_by_text:
        req.needed_by_text = a.needed_by[:100]
    if a.forms and not req.product_form:
        req.product_form = ", ".join(a.forms)[:100]
    if a.customer_type and not req.customer_type:
        req.customer_type = a.customer_type
    if first:
        req.raw_text = raw_text
    else:
        stamp = _now().strftime("%Y-%m-%d %H:%M")
        req.notes = ((req.notes + "\n") if req.notes else "") + \
            f"[{stamp}] customer: {raw_text}"


def record_request(db, phone: str, kind: str, a: Analysis, raw_text: str, user=None):
    """Create the request, or update today's open one for the same species."""
    from app.models.sourcing_request import SourcingRequest
    assert kind in KINDS
    phone = clean_phone(phone)
    since = _now() - timedelta(hours=24)

    q = (db.query(SourcingRequest)
           .filter(SourcingRequest.phone_number == phone,
                   SourcingRequest.kind == kind,
                   SourcingRequest.status.in_(OPEN_STATUSES),
                   SourcingRequest.created_at >= since))
    if kind == "sourcing" and a.species_key:
        q = q.filter(SourcingRequest.species_key == a.species_key)
    req = q.order_by(SourcingRequest.id.desc()).first()

    created = req is None
    if created:
        req = SourcingRequest(
            kind=kind, phone_number=phone,
            user_id=getattr(user, "id", None), status="new",
            ad_source_id=latest_ad_source(db, phone),
        )
        db.add(req)
    _apply(req, a, raw_text, first=created)
    db.commit()
    db.refresh(req)
    return req, created


def open_recent_sourcing(db, phone: str, hours: int = 24):
    from app.models.sourcing_request import SourcingRequest
    since = _now() - timedelta(hours=hours)
    return (db.query(SourcingRequest)
              .filter(SourcingRequest.phone_number == clean_phone(phone),
                      SourcingRequest.kind == "sourcing",
                      SourcingRequest.status.in_(OPEN_STATUSES),
                      SourcingRequest.updated_at >= since)
              .order_by(SourcingRequest.id.desc()).first())


def add_followup(db, req, a: Analysis, raw_text: str):
    _apply(req, a, raw_text, first=False)
    db.commit()
    db.refresh(req)
    return req


def missing_for(req) -> list:
    """What we still lack on a stored request, in the order to ask for it."""
    out = []
    if not req.quantity_kg:
        out.append("how many kg")
    if not req.product_form:
        out.append("the form you want (whole, fillets, fresh or frozen)")
    if not req.town:
        out.append("your town or area")
    if not req.needed_by_text:
        out.append("the date you need it")
    return out


def analysis_from(req) -> Analysis:
    """Rebuild an Analysis from a stored request (for the summary line)."""
    return Analysis(
        species_key=req.species_key, species_text=req.species_text,
        quantity_kg=float(req.quantity_kg) if req.quantity_kg is not None else None,
        town=req.town, needed_by=req.needed_by_text,
        forms=[req.product_form] if req.product_form else [],
        customer_type=req.customer_type,
    )
