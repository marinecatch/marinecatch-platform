"""
WhatsApp alerts to MarineCatch staff when a buyer request needs a person.

A business can only send free text inside 24 hours of the other person's last
message. Alerts to staff are business-initiated, so they use an approved
message template. Create this template once in WhatsApp Manager (category
Utility, language English), with exactly this body:

    New buyer request on MarineCatch Africa. {{1}}. Buyer: {{2}}. Please reply on WhatsApp and update the Buyer Requests page.

Template name: new_buyer_request (or set WHATSAPP_ALERT_TEMPLATE).

Settings (environment):
    STAFF_ALERT_PHONES        comma-separated numbers, 2547XXXXXXXX
    WHATSAPP_ALERT_TEMPLATE   template name
    WHATSAPP_ALERT_TEMPLATE_LANG   language code, default en

Alerts are sent only between 6am and 8pm Nairobi time and only for a NEW
request, not for an update to an existing one. Outside those hours nothing is
sent; the request waits on the Buyer Requests page. With no phones set, this
does nothing.
"""
import re
from datetime import datetime, timedelta, timezone

QUIET_START_HOUR = 20   # 8pm
QUIET_END_HOUR = 6      # 6am
EAT = timezone(timedelta(hours=3))

KIND_LABEL = {
    "sourcing": "Fish request",
    "delivery_query": "Delivery question",
    "human_request": "Asked for a person",
}


def should_alert(now_utc: datetime) -> bool:
    """True from 6:00 up to (not including) 20:00 Nairobi time."""
    hour = now_utc.astimezone(EAT).hour
    return QUIET_END_HOUR <= hour < QUIET_START_HOUR


def _param(text: str, limit: int = 120) -> str:
    """Template values may not hold new lines, tabs or runs of spaces."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    return (t[:limit] or "-")


def parse_phones(raw: str) -> list:
    out = []
    for p in (raw or "").split(","):
        p = p.strip().replace("+", "").replace(" ", "")
        if p.startswith("0"):
            p = "254" + p[1:]
        if p.isdigit() and len(p) >= 11:
            out.append(p)
    return out


def alert_params(kind: str, summary: str, buyer_phone: str) -> list:
    label = KIND_LABEL.get(kind, "Request")
    what = f"{label}: {summary}" if summary else label
    return [_param(what), _param(buyer_phone, 20)]


async def notify_new_request(kind: str, summary: str, buyer_phone: str) -> int:
    """Send the alert to each staff number. Never raises. Returns how many were sent."""
    try:
        from app.config import settings
        from app.services.whatsapp_service import send_template
        phones = parse_phones(getattr(settings, "STAFF_ALERT_PHONES", ""))
        if not phones or not should_alert(datetime.now(timezone.utc)):
            return 0
        params = alert_params(kind, summary, buyer_phone)
        sent = 0
        for phone in phones:
            result = await send_template(
                phone, settings.WHATSAPP_ALERT_TEMPLATE,
                settings.WHATSAPP_ALERT_TEMPLATE_LANG, params)
            if isinstance(result, dict) and result.get("messages"):
                sent += 1
            else:
                print(f"Staff alert not sent to {phone}: {result}")
        return sent
    except Exception as e:
        print(f"Staff alert failed: {e}")
        return 0
