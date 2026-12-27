"""
Wholesale verification rules: pure, no database.

A buyer organization gets wholesale prices only when it is an eligible
type, its profile is complete, and the evidence on file covers three
things: a registration proof, a trust signal, and a phone call by an admin.
"""

# Business types that buy for their own kitchen or for resale
ELIGIBLE_ORG_TYPES = (
    "hotel", "restaurant", "wholesaler", "retailer",
    "aggregator", "processor", "exporter",
)

EVIDENCE_TYPES = (
    "kra_pin", "business_permit", "company_registration",
    "premises_photo", "business_till_payment",
    "trade_reference", "admin_call",
)

REGISTRATION_EVIDENCE = ("kra_pin", "business_permit", "company_registration")
TRUST_EVIDENCE = ("premises_photo", "business_till_payment")

def _value(v):
    return getattr(v, "value", v)


def wholesale_checklist(org_type, profile, accepted_evidence):
    """
    Returns a list of {"item", "ok", "detail"}.

    profile: dict with name, address, city, county, phone, email.
    accepted_evidence: evidence types an admin has accepted.
    """
    accepted = set(accepted_evidence or [])
    org_type = _value(org_type)
    profile = profile or {}
    has = lambda k: bool(str(profile.get(k) or "").strip())

    rows = [
        {"item": "Eligible business type",
         "ok": org_type in ELIGIBLE_ORG_TYPES,
         "detail": f"{org_type or 'not set'}; eligible types: "
                   + ", ".join(ELIGIBLE_ORG_TYPES)},
        {"item": "Business name", "ok": has("name"), "detail": "name"},
        {"item": "Location",
         "ok": has("city") and (has("address") or has("county")),
         "detail": "city, and an address or county"},
        {"item": "Contact phone and email",
         "ok": has("phone") and has("email"), "detail": "both are needed"},
        {"item": "Registration proof",
         "ok": bool(accepted & set(REGISTRATION_EVIDENCE)),
         "detail": "accepted: KRA PIN, business permit or company registration"},
        {"item": "Trust signal",
         "ok": bool(accepted & set(TRUST_EVIDENCE)),
         "detail": "accepted: premises photo or payment from a business till or account"},
        {"item": "Admin phone call",
         "ok": "admin_call" in accepted,
         "detail": "an admin has called the business and accepted the call record"},
    ]
    return rows


def is_eligible(checklist):
    return all(row["ok"] for row in checklist)


def missing_items(checklist):
    return [row["item"] for row in checklist if not row["ok"]]


def org_code_prefix(name):
    """First word of the name, letters only, upper case, at most 10 characters."""
    word = "".join(ch for ch in (name or "").split(" ")[0] if ch.isalpha())
    return (word.upper() or "ORG")[:10]