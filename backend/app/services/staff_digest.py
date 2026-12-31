"""
Morning digest of buyer requests that arrived while staff alerts were off.

Instant alerts (staff_alert.py) are sent only between 6am and 8pm Nairobi time.
Requests that arrive from 8pm to 6am wait on the Buyer Requests page. Once a day,
from 6am, this sends ONE message listing them, so nothing sits unseen.

Create this template once in WhatsApp Manager (category Utility, language
English) with exactly this body:

    Good morning. {{1}} buyer request(s) came in overnight: {{2}}. Please reply on WhatsApp and update the Buyer Requests page.

Template name: overnight_requests_digest (or set WHATSAPP_DIGEST_TEMPLATE).
It goes to the same STAFF_ALERT_PHONES. Nothing is sent when there were no
overnight requests. A failed send is retried on the next checks, up to 3 tries.
"""
from datetime import datetime, timedelta, timezone

from app.services.staff_alert import (
    EAT, QUIET_END_HOUR, QUIET_START_HOUR, KIND_LABEL, _param, parse_phones)

DIGEST_FROM_HOUR = QUIET_END_HOUR        # 6am: first moment it may be sent
DIGEST_UNTIL_HOUR = 11                   # after this the morning has passed; skip the day
MAX_ATTEMPTS = 3
PARAM_LIMIT = 900


def eat_day(now_utc):
    return now_utc.astimezone(EAT).date()


def is_due(now_utc):
    """True from 6:00 up to (not including) 11:00 Nairobi time."""
    return DIGEST_FROM_HOUR <= now_utc.astimezone(EAT).hour < DIGEST_UNTIL_HOUR


def quiet_window(now_utc):
    """(start, end) in UTC: yesterday 20:00 to today 06:00 Nairobi time."""
    day = now_utc.astimezone(EAT).date()
    end = datetime(day.year, day.month, day.day, QUIET_END_HOUR, tzinfo=EAT)
    start = end - timedelta(hours=24 - QUIET_START_HOUR + QUIET_END_HOUR)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def _line(r):
    bits = [r.species_text or r.species_key or "", f"{float(r.quantity_kg):g}kg" if r.quantity_kg else "",
            (r.town or "").title()]
    what = ", ".join(b for b in bits if b)
    label = KIND_LABEL.get(r.kind, "Request")
    who = r.phone_number or ""
    return f"{label}: {what} ({who})" if what else f"{label} ({who})"


def build_params(requests):
    """[count, list] for the template. The list fits the template limit and has no new lines."""
    lines = [_param(_line(r), 100) for r in requests]
    shown, used = [], 0
    for i, line in enumerate(lines):
        extra = len(lines) - i
        reserve = len(f" | +{extra} more, see the Buyer Requests page") if i < len(lines) else 0
        if used + len(line) + 3 + reserve > PARAM_LIMIT and shown:
            shown.append(f"+{len(lines) - i} more, see the Buyer Requests page")
            break
        shown.append(line)
        used += len(line) + 3
    return [str(len(requests)), " | ".join(shown) if shown else "-"]


class DbRepo:
    """The database side. Tests use a fake with the same three methods."""
    def __init__(self, db):
        self.db = db

    def claim(self, day):
        """True if this worker may send today's digest (not sent, not claimed, tries left)."""
        from sqlalchemy.exc import IntegrityError
        from app.models.staff_digest import StaffDigest
        row = self.db.query(StaffDigest).filter(StaffDigest.digest_date == day).with_for_update().first()
        if row is None:
            try:
                self.db.add(StaffDigest(digest_date=day, status="claimed", attempts=1))
                self.db.commit()
                return True
            except IntegrityError:
                self.db.rollback()
                return False
        if row.status == "sent" or row.attempts >= MAX_ATTEMPTS:
            self.db.rollback()
            return False
        if row.status == "failed":
            row.status, row.attempts = "claimed", row.attempts + 1
            self.db.commit()
            return True
        self.db.rollback()
        return False

    def requests(self, start, end):
        from app.models.sourcing_request import SourcingRequest
        return (self.db.query(SourcingRequest)
                .filter(SourcingRequest.created_at >= start, SourcingRequest.created_at < end,
                        SourcingRequest.status == "new")
                .order_by(SourcingRequest.created_at).all())

    def finish(self, day, ok, count, error=None):
        from app.models.staff_digest import StaffDigest
        row = self.db.query(StaffDigest).filter(StaffDigest.digest_date == day).first()
        row.status = "sent" if ok else "failed"
        row.request_count = count
        row.last_error = None if ok else (error or "")[:500]
        self.db.commit()


async def run_if_due(repo, now_utc, send, phones, template, lang, force=False):
    """
    Send today's digest if it is due and not yet sent. send(phone, name, lang, params)
    returns the WhatsApp response. Returns the number of staff messages sent.
    Never raises.
    """
    try:
        phones = parse_phones(phones) if isinstance(phones, str) else phones
        if not phones or not (force or is_due(now_utc)):
            return 0
        day = eat_day(now_utc)
        if not force and not repo.claim(day):
            return 0
        start, end = quiet_window(now_utc)
        reqs = repo.requests(start, end)
        if not reqs:
            if not force:
                repo.finish(day, True, 0)
            return 0
        params = build_params(reqs)
        sent = 0
        errors = []
        for phone in phones:
            result = await send(phone, template, lang, params)
            if isinstance(result, dict) and result.get("messages"):
                sent += 1
            else:
                errors.append(f"{phone}: {result}")
        if not force:
            repo.finish(day, sent > 0, len(reqs), "; ".join(errors))
        return sent
    except Exception as e:
        print(f"Morning digest failed: {e}")
        try:
            if not force:
                repo.finish(eat_day(now_utc), False, 0, str(e))
        except Exception:
            pass
        return 0
