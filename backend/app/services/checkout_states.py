"""
Checkout attempt states and the moves allowed between them.
Pure, so the rules can be tested without a database.

created -> reserved -> stk_initiated -> awaiting_payment -> paid
Any waiting state can end as failed or expired, and anything that cannot be
settled automatically becomes reconciliation_required for a person to resolve.
"""
import hashlib
import re

CREATED = "created"
RESERVED = "reserved"
STK_INITIATED = "stk_initiated"
AWAITING_PAYMENT = "awaiting_payment"
PAID = "paid"
FAILED = "failed"
EXPIRED = "expired"
RECON = "reconciliation_required"

ALLOWED = {
    CREATED:          {RESERVED, FAILED},
    RESERVED:         {STK_INITIATED, FAILED, EXPIRED},
    STK_INITIATED:    {AWAITING_PAYMENT, FAILED, RECON},
    AWAITING_PAYMENT: {PAID, FAILED, EXPIRED, RECON},
    EXPIRED:          {RECON},          # a late payment arrives after expiry
    FAILED:           {RECON},
    RECON:            {PAID, FAILED},   # after a person resolves it
    PAID:             set(),
}

# states whose stock is still held and that the expiry job may release
OPEN = (RESERVED, STK_INITIATED, AWAITING_PAYMENT)


class IllegalTransition(Exception):
    pass


def can_move(current, new):
    return new in ALLOWED.get(current, set())


def check_move(current, new):
    if not can_move(current, new):
        raise IllegalTransition(f"checkout cannot move from {current} to {new}")


def fingerprint(items, payment_timing, buyer_id):
    """Same buyer, same lots and kg, same timing = the same checkout."""
    parts = sorted((int(i.lot_id), round(float(i.quantity_kg), 3)) for i in items)
    raw = f"{buyer_id}|{payment_timing}|" + ";".join(f"{l}:{q}" for l, q in parts)
    return hashlib.sha256(raw.encode()).hexdigest()


_PHONE = re.compile(r"^(?:\+?254|0)([17]\d{8})$")


def normalize_phone(raw):
    """254XXXXXXXXX for a valid Kenyan mobile number, otherwise None."""
    if not raw:
        return None
    cleaned = re.sub(r"[\s\-()]", "", str(raw))
    m = _PHONE.match(cleaned)
    return "254" + m.group(1) if m else None
