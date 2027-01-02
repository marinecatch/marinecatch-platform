# app/services/whatsapp_service.py
#
# WHY THIS FILE EXISTS:
# WhatsApp Cloud API integration for MarineCatch Africa.
# ONE BACKEND — MANY INTERFACES principle.
# WhatsApp calls existing services — never duplicates logic.
#
# Supports:
# - Outgoing notifications (orders, payments, shipments, payouts)
# - Incoming message routing (buyer queries, fisher updates)
# - Menu systems (structured conversations)
# - Template messages (transactional notifications)
#
# Message types:
# - Text: simple notifications
# - Template: pre-approved transactional messages
# - Interactive: buttons and lists for menus
#
# Architecture:
# whatsapp_service → sends/receives messages
# whatsapp routes → handles webhooks
# existing services → business logic (never duplicated here)

from unittest import result

import httpx
from app.config import settings
from app.services.whatsapp_security import extract_referral


# ── BASE URL ──────────────────────────────────────────────────────

def get_whatsapp_url() -> str:
    return (
        f"https://graph.facebook.com/"
        f"{settings.WHATSAPP_API_VERSION}/"
        f"{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    )


def get_headers() -> dict:
    return {
        "Authorization": f"Bearer {settings.WHATSAPP_TOKEN}",
        "Content-Type":  "application/json",
    }

def log_whatsapp_message(phone, direction, text=None, button_id=None,
                         wa_message_id=None, referral=None):
    """
    Record a WhatsApp message for the admin inbox. Never raises.

    Returns "duplicate" when this inbound message id was already recorded
    (Meta retried the delivery), otherwise "ok" or "error".
    """
    try:
        from app.database.connection import SessionLocal
        from app.models.whatsapp_message import WhatsAppMessage
        from app.models.user import User

        clean = phone.replace("+", "").replace(" ", "")
        if clean.startswith("0"):
            clean = "254" + clean[1:]

        db = SessionLocal()
        try:
            if wa_message_id and db.query(WhatsAppMessage.id).filter(
                    WhatsAppMessage.wa_message_id == wa_message_id).first():
                return "duplicate"
            user = db.query(User).filter(
                User.phone.contains(clean[-9:])
            ).first()
            role = None
            if user is not None:
                role = user.role.value if hasattr(user.role, "value") else str(user.role)
            db.add(WhatsAppMessage(
                phone_number=clean,
                direction=direction,
                message_text=text,
                button_id=button_id or None,
                sender_name=user.name if user else None,
                user_role=role or "unknown",
                wa_message_id=wa_message_id,
                **(referral or {}),
            ))
            db.commit()
            return "ok"
        except Exception as e:
            db.rollback()
            # A parallel retry won the race on the unique message id
            if wa_message_id and db.query(WhatsAppMessage.id).filter(
                    WhatsAppMessage.wa_message_id == wa_message_id).first():
                return "duplicate"
            raise
        finally:
            db.close()
    except Exception as e:
        print(f"WhatsApp log failed: {e}")
        return "error"

# ── SEND TEXT MESSAGE ─────────────────────────────────────────────

def normalize_phone(phone: str) -> str:
    """254XXXXXXXXX with no + or spaces; a leading 0 becomes 254."""
    phone = str(phone or "").replace("+", "").replace(" ", "").replace("-", "")
    if phone.startswith("0"):
        phone = "254" + phone[1:]
    return phone


async def send_text(phone: str, message: str) -> dict:
    """
    Send a plain text message to a WhatsApp number.
    phone: format 254XXXXXXXXX (no + sign)
    """
    phone = normalize_phone(phone)
    log_whatsapp_message(phone, "outbound", message)

    payload = {
        "messaging_product": "whatsapp",
        "recipient_type":    "individual",
        "to":                phone,
        "type":              "text",
        "text":              {"body": message}
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(
            get_whatsapp_url(),
            json=payload,
            headers=get_headers(),
            timeout=30.0
        )
        result = response.json()
        return result

# ── SEND A TEMPLATE MESSAGE ───────────────────────────────────────

async def send_template(phone: str, name: str, language: str, params: list) -> dict:
    """
    Send an approved message template (the only kind of message a business can
    start outside the 24-hour window). params fill {{1}}, {{2}}... in order.
    """
    payload = {
        "messaging_product": "whatsapp",
        "to":                normalize_phone(phone),
        "type":              "template",
        "template": {
            "name":     name,
            "language": {"code": language},
            "components": [{
                "type": "body",
                "parameters": [{"type": "text", "text": p} for p in params],
            }],
        },
    }
    async with httpx.AsyncClient() as client:
        response = await client.post(
            get_whatsapp_url(),
            json=payload,
            headers=get_headers(),
            timeout=30.0
        )
        return response.json()


async def send_with_fallback(phone, text, template, language, params) -> dict:
    """
    Free text first; if Meta refuses it because the 24-hour window is closed,
    send the approved template instead. Never raises.
    Returns {"sent": bool, "channel": "text"|"template"|"none", "detail": str}.
    """
    from app.services import order_status_alerts as alerts
    try:
        result = await send_text(phone, text)
        if alerts.accepted(result):
            return {"sent": True, "channel": "text", "detail": ""}
        if alerts.needs_template(result) and template:
            tres = await send_template(phone, template, language, params)
            if alerts.accepted(tres):
                return {"sent": True, "channel": "template", "detail": ""}
            return {"sent": False, "channel": "none",
                    "detail": "template: " + alerts.describe_failure(tres)}
        return {"sent": False, "channel": "none", "detail": alerts.describe_failure(result)}
    except Exception as e:
        return {"sent": False, "channel": "none", "detail": f"error: {e}"}


# ── RECEIVE MEDIA (catch/quality photos sent via WhatsApp) ────────

class WhatsAppMediaError(Exception):
    """Raised when a media_id can't be resolved to actual image bytes."""
    pass


async def download_whatsapp_media(media_id: str) -> tuple:
    """
    Two-step fetch, per Meta's Cloud API: the webhook only gives us a
    media_id, never the bytes or a durable URL. Step 1 exchanges that
    id for a short-lived download URL; step 2 fetches the bytes from
    that URL, authenticated the same way as any other Graph API call.
    Returns (data: bytes, mime_type: str).
    """
    meta_url = f"https://graph.facebook.com/{settings.WHATSAPP_API_VERSION}/{media_id}"
    async with httpx.AsyncClient() as client:
        meta_resp = await client.get(
            meta_url,
            headers={"Authorization": f"Bearer {settings.WHATSAPP_TOKEN}"},
            timeout=30.0,
        )
        if meta_resp.status_code != 200:
            raise WhatsAppMediaError(f"Could not resolve media {media_id}: {meta_resp.status_code}")
        meta = meta_resp.json()
        download_url = meta.get("url")
        mime_type = meta.get("mime_type", "image/jpeg")
        if not download_url:
            raise WhatsAppMediaError(f"No download URL returned for media {media_id}")

        file_resp = await client.get(
            download_url,
            headers={"Authorization": f"Bearer {settings.WHATSAPP_TOKEN}"},
            timeout=30.0,
        )
        if file_resp.status_code != 200:
            raise WhatsAppMediaError(f"Could not download media {media_id}: {file_resp.status_code}")
        return file_resp.content, mime_type


# ── SEND INTERACTIVE MENU ─────────────────────────────────────────

async def send_menu(
    phone:   str,
    header:  str,
    body:    str,
    footer:  str,
    buttons: list,
) -> dict:
    """
    Send an interactive button menu.
    Max 3 buttons per message.
    buttons: [{"id": "btn_1", "title": "View Fish"}]
    """
    phone = phone.replace("+", "").replace(" ", "")
    if phone.startswith("0"):
        log_whatsapp_message(
            phone,
            "outbound",
            f"[MENU] {header} | {body} | Buttons: " + ", ".join(b["title"] for b in buttons)
        )
        phone = "254" + phone[1:]

    payload = {
        "messaging_product": "whatsapp",
        "recipient_type":    "individual",
        "to":                phone,
        "type":              "interactive",
        "interactive": {
            "type": "button",
            "header": {
                "type": "text",
                "text": header
            },
            "body":   {"text": body},
            "footer": {"text": footer},
            "action": {
                "buttons": [
                    {
                        "type":  "reply",
                        "reply": {
                            "id":    btn["id"],
                            "title": btn["title"]
                        }
                    }
                    for btn in buttons[:3]
                ]
            }
        }
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(
            get_whatsapp_url(),
            json=payload,
            headers=get_headers(),
            timeout=30.0
        )
        result = response.json()
        return result


# ── SEND LIST MENU ────────────────────────────────────────────────

async def send_list_menu(
    phone:    str,
    header:   str,
    body:     str,
    footer:   str,
    button:   str,
    sections: list,
) -> dict:
    """
    Send an interactive list menu.
    Good for showing inventory or order options.
    sections: [{"title": "Available Fish", "rows": [{"id": "r1", "title": "Tuna", "description": "85kg @ KES 780/kg"}]}]
    """
    phone = phone.replace("+", "").replace(" ", "")
    if phone.startswith("0"):
        phone = "254" + phone[1:]

    payload = {
        "messaging_product": "whatsapp",
        "recipient_type":    "individual",
        "to":                phone,
        "type":              "interactive",
        "interactive": {
            "type":   "list",
            "header": {"type": "text", "text": header},
            "body":   {"text": body},
            "footer": {"text": footer},
            "action": {
                "button":   button,
                "sections": sections
            }
        }
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(
            get_whatsapp_url(),
            json=payload,
            headers=get_headers(),
            timeout=30.0
        )
        return response.json()


# ── NOTIFICATION TEMPLATES ────────────────────────────────────────
# These are the key business notifications MarineCatch sends.
# All call send_text — template approval comes later for production.

async def notify_order_confirmed(
    phone:      str,
    buyer_name: str,
    order_id:   int,
    species:    str,
    quantity_kg: float,
    total_kes:  float,
    reference:  str,
) -> dict:
    """Notify buyer when their order is confirmed."""
    message = (
        f"✅ *Order Confirmed — MarineCatch Africa*\n\n"
        f"Hello {buyer_name},\n\n"
        f"Your order has been confirmed:\n"
        f"• Order ID: #{order_id}\n"
        f"• Species: {species.title()}\n"
        f"• Quantity: {quantity_kg}kg\n"
        f"• Total: KES {total_kes:,.0f}\n"
        f"• Reference: {reference}\n\n"
        f"We will notify you when your order is dispatched.\n\n"
        f"MarineCatch Africa 🐟"
    )
    return await send_text(phone, message)


async def notify_payment_received(
    phone:      str,
    buyer_name: str,
    amount_kes: float,
    reference:  str,
    order_id:   int,
) -> dict:
    """Notify buyer when payment is confirmed."""
    message = (
        f"💰 *Payment Received — MarineCatch Africa*\n\n"
        f"Hello {buyer_name},\n\n"
        f"We have received your payment:\n"
        f"• Amount: KES {amount_kes:,.0f}\n"
        f"• Reference: {reference}\n"
        f"• Order ID: #{order_id}\n\n"
        f"Your order is now being prepared.\n\n"
        f"MarineCatch Africa 🐟"
    )
    return await send_text(phone, message)


async def notify_order_dispatched(
    phone:        str,
    buyer_name:   str,
    order_id:     int,
    species:      str,
    driver_name:  str,
    driver_phone: str,
    vehicle_reg:  str,
    estimated_delivery: str,
) -> dict:
    """Notify buyer when order is dispatched."""
    message = (
        f"🚚 *Order Dispatched — MarineCatch Africa*\n\n"
        f"Hello {buyer_name},\n\n"
        f"Your {species.title()} (Order #{order_id}) is on its way!\n\n"
        f"*Driver Details:*\n"
        f"• Name: {driver_name}\n"
        f"• Phone: {driver_phone}\n"
        f"• Vehicle: {vehicle_reg}\n"
        f"• Est. Delivery: {estimated_delivery}\n\n"
        f"Please ensure someone is available to receive the order.\n\n"
        f"MarineCatch Africa 🐟"
    )
    return await send_text(phone, message)


async def notify_fisher_payout(
    phone:        str,
    fisher_name:  str,
    amount_kes:   float,
    species:      str,
    quantity_kg:  float,
    reference:    str,
) -> dict:
    """Notify fisher when their payout is initiated."""
    message = (
        f"💚 *Payout Initiated — MarineCatch Africa*\n\n"
        f"Habari {fisher_name},\n\n"
        f"Malipo yako yametumwa:\n"
        f"• Kiasi: KES {amount_kes:,.0f}\n"
        f"• Samaki: {species.title()} ({quantity_kg}kg)\n"
        f"• Kumbukumbu: {reference}\n\n"
        f"Pesa itafika kwenye M-Pesa yako hivi karibuni.\n\n"
        f"Asante kwa kazi yako! 🐟\n"
        f"MarineCatch Africa"
    )
    return await send_text(phone, message)


async def notify_admin_alert(
    phone:   str,
    subject: str,
    details: str,
) -> dict:
    """Send operational alert to admin."""
    message = (
        f"🔔 *Admin Alert — MarineCatch Africa*\n\n"
        f"*{subject}*\n\n"
        f"{details}\n\n"
        f"— MarineCatch System"
    )
    return await send_text(phone, message)


async def notify_cold_chain_breach(
    phone:         str,
    shipment_ref:  str,
    temperature:   float,
    threshold:     float,
    driver_name:   str,
) -> dict:
    """Alert admin/driver of cold chain breach."""
    message = (
        f"🚨 *COLD CHAIN BREACH — MarineCatch Africa*\n\n"
        f"Shipment: {shipment_ref}\n"
        f"Temperature: {temperature}°C (Threshold: {threshold}°C)\n"
        f"Driver: {driver_name}\n\n"
        f"*Immediate action required.*\n"
        f"Check refrigeration unit and contact operations team.\n\n"
        f"MarineCatch Africa — Operations"
    )
    return await send_text(phone, message)


# ── INCOMING MESSAGE PARSER ───────────────────────────────────────

def parse_incoming_message(webhook_data: dict) -> dict:
    """
    Parse incoming WhatsApp webhook payload.
    Returns structured message data for routing.
    """
    try:
        entry   = webhook_data.get("entry", [])[0]
        changes = entry.get("changes", [])[0]
        value   = changes.get("value", {})

        messages = value.get("messages", [])
        if not messages:
            return {"type": "no_message"}

        msg     = messages[0]
        from_phone = msg.get("from", "")
        msg_type   = msg.get("type", "")
        msg_id     = msg.get("id", "")

        result = {
            "from_phone": from_phone,
            "msg_type":   msg_type,
            "msg_id":     msg_id,
            "text":       None,
            "button_id":  None,
            "list_id":    None,
            "referral":   extract_referral(msg),
            "media_id":   None,
            "mime_type":  None,
            "caption":    None,
        }

        if msg_type == "text":
            result["text"] = msg.get("text", {}).get("body", "").strip()

        elif msg_type == "interactive":
            interactive = msg.get("interactive", {})
            itype = interactive.get("type", "")
            if itype == "button_reply":
                result["button_id"] = interactive.get("button_reply", {}).get("id")
                result["text"]      = interactive.get("button_reply", {}).get("title")
            elif itype == "list_reply":
                result["list_id"] = interactive.get("list_reply", {}).get("id")
                result["text"]    = interactive.get("list_reply", {}).get("title")

        elif msg_type == "image":
            # Catch-evidence photos sent as a normal WhatsApp image message
            # (with or without a caption). The media itself isn't in this
            # payload — just a media_id we fetch separately, since Meta
            # only hosts it for a limited time.
            image = msg.get("image", {})
            result["media_id"]  = image.get("id")
            result["mime_type"] = image.get("mime_type")
            result["caption"]   = image.get("caption")

        return result

    except Exception as e:
        return {"type": "parse_error", "error": str(e)}