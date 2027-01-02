"""
Buyer alerts when an admin moves an order to a new stage.

Free WhatsApp text only reaches a buyer who messaged MarineCatch in the last
24 hours. Meta refuses it otherwise (error 131047) and the request still
returns normally, so the alert used to vanish. When that happens we send an
approved template instead. Create this template once in WhatsApp Manager
(category Utility, language English), with exactly this body:

    MarineCatch Africa order update. Order #{{1}} ({{2}}) is now {{3}}. Track it at marinecatchafrica.com/track

Template name: order_status_update (or set WHATSAPP_ORDER_TEMPLATE).
"""
import re

TRACK = "Track your order: https://marinecatchafrica.com/track\n"
SIGN = "MarineCatch Africa 🐟"

LABELS = {
    "confirmed": "confirmed",
    "preparing": "being prepared for dispatch",
    "dispatched": "dispatched and on its way to you",
    "delivered": "delivered",
    "completed": "completed",
    "cancelled": "cancelled",
}

RE_ENGAGEMENT_CODES = (131047, 131051, 470)


def status_text(status, order_id, quantity_kg, species):
    """The free-text message for a stage, or None when no alert is sent."""
    what = f"{quantity_kg}kg {species}"
    t = {
        "confirmed": f"✅ *Order Confirmed*\n\nYour order #{order_id} for {what} has been confirmed.\n\n{TRACK}{SIGN}",
        "preparing": f"🔧 *Order Being Prepared*\n\nOrder #{order_id} — {what}\nis being prepared for dispatch.\n\n{TRACK}{SIGN}",
        "dispatched": f"🚚 *Order Dispatched*\n\nOrder #{order_id} — {what}\nis on its way to you.\n\n{TRACK}{SIGN}",
        "delivered": f"📦 *Order Delivered*\n\nOrder #{order_id} — {what}\nhas been delivered. Thank you for choosing MarineCatch!\n\n{SIGN}",
        "completed": f"✅ *Order Completed*\n\nOrder #{order_id} is now complete.\nThank you for your business!\n\n{SIGN}",
        "cancelled": f"❌ *Order Cancelled*\n\nOrder #{order_id} has been cancelled.\nContact us if you have questions.\n\n{SIGN}",
    }
    return t.get(status)


def _clean(x, limit=60):
    return (re.sub(r"\s+", " ", str(x or "")).strip()[:limit] or "-")


def template_params(status, order_id, quantity_kg, species):
    """Values for {{1}} {{2}} {{3}} of the order_status_update template."""
    return [_clean(order_id, 20), _clean(f"{quantity_kg}kg {species}"),
            _clean(LABELS.get(status, status))]


def accepted(result):
    """True when Meta took the message for delivery."""
    return isinstance(result, dict) and bool(result.get("messages")) and not result.get("error")


def error_code(result):
    err = (result or {}).get("error") if isinstance(result, dict) else None
    code = err.get("code") if isinstance(err, dict) else None
    try:
        return int(code)
    except (TypeError, ValueError):
        return None


def needs_template(result):
    """True when free text was refused only because the 24-hour window is closed."""
    return error_code(result) in RE_ENGAGEMENT_CODES


def describe_failure(result):
    err = (result or {}).get("error") if isinstance(result, dict) else None
    if isinstance(err, dict):
        return f"{err.get('code')}: {err.get('message') or err.get('error_data') or 'refused'}"
    return "no response from WhatsApp" if not result else str(result)[:200]
