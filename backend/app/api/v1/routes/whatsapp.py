# app/api/v1/routes/whatsapp.py
#
# WHY THIS FILE EXISTS:
# WhatsApp webhook handler and outbound notification endpoints.
# ONE BACKEND — MANY INTERFACES.
# All business logic stays in existing services.
#
# Endpoints:
# GET  /whatsapp/webhook    → Meta webhook verification
# POST /whatsapp/webhook    → Incoming message handler
# POST /whatsapp/notify/order-confirmed   → Notify buyer
# POST /whatsapp/notify/payment-received  → Notify buyer
# POST /whatsapp/notify/dispatched        → Notify buyer
# POST /whatsapp/notify/fisher-payout     → Notify fisher
# POST /whatsapp/notify/admin-alert       → Alert admin
# POST /whatsapp/notify/cold-chain-breach → Cold chain alert

from fastapi import APIRouter, Request, Response, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from app.config import settings
from app.services import product_catalog, product_forms, whatsapp_menu
from app.services import buyer_faq as faq
from app.database.connection import get_db
from app.api.v1.routes.users import get_current_user
from app.services.whatsapp_service import (
    send_text,
    send_menu,
    notify_order_confirmed,
    notify_payment_received,
    notify_order_dispatched,
    notify_fisher_payout,
    notify_admin_alert,
    notify_cold_chain_breach,
    parse_incoming_message,
)

router = APIRouter(prefix="/whatsapp", tags=["WhatsApp"])


# ── SCHEMAS ───────────────────────────────────────────────────────

class OrderConfirmedNotification(BaseModel):
    phone:       str
    buyer_name:  str
    order_id:    int
    species:     str
    quantity_kg: float
    total_kes:   float
    reference:   str


class PaymentNotification(BaseModel):
    phone:      str
    buyer_name: str
    amount_kes: float
    reference:  str
    order_id:   int


class DispatchNotification(BaseModel):
    phone:               str
    buyer_name:          str
    order_id:            int
    species:             str
    driver_name:         str
    driver_phone:        str
    vehicle_reg:         str
    estimated_delivery:  str


class PayoutNotification(BaseModel):
    phone:       str
    fisher_name: str
    amount_kes:  float
    species:     str
    quantity_kg: float
    reference:   str


class AdminAlert(BaseModel):
    phone:   str
    subject: str
    details: str


class ColdChainAlert(BaseModel):
    phone:        str
    shipment_ref: str
    temperature:  float
    threshold:    float
    driver_name:  str


# ── WEBHOOK VERIFICATION ──────────────────────────────────────────

@router.get("/webhook")
async def verify_webhook(
    hub_mode:       str = Query(None, alias="hub.mode"),
    hub_challenge:  str = Query(None, alias="hub.challenge"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
):
    """
    Meta webhook verification endpoint.
    Meta sends a GET request to verify your webhook URL.
    Must respond with hub.challenge if token matches.
    """
    if hub_mode == "subscribe" and hub_verify_token == settings.WHATSAPP_VERIFY_TOKEN:
        return Response(content=hub_challenge, media_type="text/plain")
    raise HTTPException(status_code=403, detail="Webhook verification failed")


# ── INCOMING MESSAGE HANDLER ──────────────────────────────────────

@router.post("/webhook")
async def handle_incoming(
    request: Request,
    db: Session = Depends(get_db),
):
    # Read the raw body once: the signature is computed over exactly these bytes.
    raw = await request.body()

    # Only Meta may post here. Enforced as soon as WHATSAPP_APP_SECRET is set;
    # until then calls are accepted (and a warning is printed) so deploying
    # this change cannot cut off the live webhook.
    from app.services.whatsapp_security import verify_signature
    if settings.WHATSAPP_APP_SECRET:
        if not verify_signature(raw, request.headers.get("X-Hub-Signature-256"),
                                settings.WHATSAPP_APP_SECRET):
            raise HTTPException(status_code=403, detail="Invalid signature")
    else:
        print("WARNING: WHATSAPP_APP_SECRET is not set; webhook signatures are not checked")

    try:
        import json as _json
        body = _json.loads(raw)
    except Exception:
        return {"status": "ok"}

    msg = parse_incoming_message(body)

    if msg.get("type") in ["no_message", "parse_error"]:
        return {"status": "ok"}

    from_phone = msg.get("from_phone", "")
    text       = (msg.get("text") or "").lower().strip()
    button_id  = msg.get("button_id", "")
    msg_type   = msg.get("msg_type", "")
    media_id   = msg.get("media_id")
    msg_id     = msg.get("msg_id", "")


    # Record the message first. Meta retries a delivery it thinks failed, and a
    # retried message must not place a second order.
    from app.services.whatsapp_service import log_whatsapp_message
    status = log_whatsapp_message(
        from_phone, "inbound", text, button_id,
        wa_message_id=msg.get("msg_id") or None,
        referral=msg.get("referral") or None,
    )
    if status == "duplicate":
        return {"status": "ok"}

    try:
        await route_incoming_message(
            db=db,
            from_phone=from_phone,
            text=text,
            button_id=button_id,
            msg_type=msg_type,
            media_id=media_id,
            msg_id=msg_id,
        )
    except Exception as e:
        import traceback
        print(f"WA ERROR: {e}")
        print(traceback.format_exc())

    return {"status": "ok"}


async def route_incoming_message(
    db:         Session,
    from_phone: str,
    text:       str,
    button_id:  str,
    msg_type:   str = "text",
    media_id:   str = None,
    msg_id:     str = "",
):
    # TODO POST-LAUNCH:
    # - Logistics coordination with drivers
    # - Multilingual: Swahili menus for coastal fisher communities

    from app.services.inventory_service import get_available_lots
    from app.models.order import Order
    from app.models.user import User, UserRole
    from app.models.inventory_lot import InventoryLot
    from app.models.payment import PaymentTransaction, PayoutStatus
    from app.services.whatsapp_service import log_whatsapp_message

    # ── IDENTIFY USER ROLE ────────────────────────────────────
    clean_phone = from_phone.replace("+", "").replace(" ", "")
    user = db.query(User).filter(
        User.phone.contains(clean_phone[-9:])
    ).first()

    user_role = user.role if user else "unknown"
    # The inbound message is already logged by the webhook handler.

    # ── ROUTE BY ROLE ─────────────────────────────────────────
    if user_role == "fisher":
        if msg_type == "image" and media_id:
            await handle_fisher_catch_photo(db, from_phone, user, media_id, msg_id)
            return
        await route_fisher_message(db, from_phone, text, button_id, user)
    else:
        await route_buyer_message(db, from_phone, text, button_id, user)


async def handle_fisher_catch_photo(
    db:         Session,
    from_phone: str,
    fisher,
    media_id:   str,
    msg_id:     str,
):
    """
    A fisher sent a photo via WhatsApp (after logging a catch with
    *CATCH species weight site*). Attaches it to whichever catch is
    currently open for them: the draft they're mid-submitting, or —
    if that's already been accepted into a lot — their most recent
    lot, so a photo sent a bit late still lands somewhere sensible.
    Never blocks or changes the catch/lot itself; a failed photo
    just gets a friendly reply, nothing about the catch is undone.
    """
    from app.services.whatsapp_service import send_text, download_whatsapp_media, WhatsAppMediaError
    from app.services.catch_draft_service import get_latest_open_draft_for_fisher
    from app.models.inventory_lot import InventoryLot
    import app.services.image_service as image_service
    from app.models.catch_image import ImageKind
    from app.services.image_service import ImageValidationError

    draft = get_latest_open_draft_for_fisher(db, fisher.id)
    lot = None
    if not draft:
        lot = (
            db.query(InventoryLot)
            .filter(InventoryLot.source_user_id == fisher.id)
            .order_by(InventoryLot.created_at.desc())
            .first()
        )

    if not draft and not lot:
        await send_text(
            from_phone,
            "📸 Got your photo, but you don't have a catch logged yet.\n\n"
            "Send *CATCH species weight site* first, then send the photo."
        )
        return

    try:
        data, _mime = await download_whatsapp_media(media_id)
    except WhatsAppMediaError:
        await send_text(
            from_phone,
            "📸 We received your photo but couldn't download it from WhatsApp. "
            "Please try sending it again."
        )
        return

    try:
        image_service.process_and_store_image(
            db, data,
            draft_id=draft.id if draft else None,
            lot_id=lot.id if lot else None,
            kind=ImageKind.CATCH.value,
            uploaded_by_user_id=fisher.id,
            channel="whatsapp",
            whatsapp_message_id=msg_id,
        )
    except ImageValidationError as e:
        await send_text(from_phone, f"📸 That photo couldn't be used: {e}\n\nPlease try another photo.")
        return
    except Exception:
        await send_text(
            from_phone,
            "📸 Got your photo but something went wrong saving it. "
            "Please try again, or contact support: +254707939810"
        )
        return

    what = draft.species.title() if draft and draft.species else (lot.species.title() if lot else "your catch")
    await send_text(from_phone, f"✅ Photo received for {what}. Asante! 🐟")


async def route_fisher_message(
    db:         Session,
    from_phone: str,
    text:       str,
    button_id:  str,
    fisher,
):
    """Handle incoming messages from fishers."""
    from app.services.inventory_service import get_available_lots
    from app.models.order import Order
    from app.models.payment import PaymentTransaction, PayoutStatus
    from app.models.inventory_lot import InventoryLot, LotStatus, OwnershipType
    from datetime import datetime, timezone

    fisher_name = fisher.name.split()[0] if fisher else "Fisher"

    # ── KRA PIN SELF-SUBMISSION ────────────────────────────────
    if text.upper().startswith("KRA "):
        kra_pin = text[4:].strip().upper()
        # Basic KRA PIN format validation: Letter + 9 digits + Letter
        if len(kra_pin) == 11 and kra_pin[0].isalpha() and kra_pin[-1].isalpha() \
                and kra_pin[1:10].isdigit():
            try:
                from app.services.member_id_service import verify_kra
                profile = verify_kra(db, fisher.id, kra_pin, "Self-submitted via WhatsApp")
                await send_text(
                    from_phone,
                    f"✅ *KRA PIN Recorded!*\n\n"
                    f"PIN: {kra_pin}\n"
                    f"Member ID: {profile.member_id}\n\n"
                    f"Our team will verify this and unlock access to "
                    f"hotels, processors, and export buyers within "
                    f"24 hours.\n\n"
                    f"Asante {fisher_name}! 🐟\n"
                    f"MarineCatch Africa"
                )
            except Exception as e:
                await send_text(
                    from_phone,
                    "Sorry, we couldn't save your KRA PIN. Please try again "
                    "or contact support: +254707939810"
                )
        else:
            await send_text(
                from_phone,
                f"❌ Invalid KRA PIN format.\n\n"
                f"A KRA PIN looks like: A123456789B\n"
                f"(1 letter, 9 digits, 1 letter)\n\n"
                f"Try again: *KRA A123456789B*"
            )
        return

    # ── FISHER MAIN MENU ──────────────────────────────────────
    if text in ["hi", "hello", "habari", "menu", "start", "help"]:
        await send_menu(
            phone=   from_phone,
            header=  f"Habari {fisher_name}! 🐟",
            body=    whatsapp_menu.fisher_menu_body(),
            footer=  "Powered by MarineCatch Africa",
            buttons=[
                {"id": "fisher_catch",   "title": "Log Catch 🐠"},
                {"id": "fisher_payout",  "title": "My Payouts 💚"},
                {"id": "fisher_prices",  "title": "Check Prices 💰"},
            ]
        )
        return

    # ── LOG CATCH — Step 1: species, weight, site ─────────────────
    if text in ["log catch", "catch", "samaki", "ingiza"] or button_id == "fisher_catch":
        await send_text(
            from_phone,
            f"🎣 *Log Your Catch*\n\n"
            f"Type your catch details:\n\n"
            f"*CATCH species weight site*\n\n"
            f"Examples:\n"
            f"• CATCH tuna 45 kibuyuni\n"
            f"• CATCH octopus 20 shimoni\n"
            f"• CATCH prawns 30 kinondo\n\n"
            f"Available sites: kibuyuni, kinondo, shimoni, ukunda, vanga\n\n"
            f"Type MENU to go back."
        )
        return

    # ── CATCH SUBMISSION — Step 1: create draft, ask for price ────
    if text.startswith("catch "):
        parts = text.split()
        if len(parts) >= 4:
            species_input = (product_catalog.find_species(db, parts[1]) or parts[1]).lower()
            weight_str    = parts[2]
            site_input    = parts[3].lower()

            valid_species = sorted(product_catalog.known_species(db))
            valid_sites   = ["kibuyuni", "kinondo", "shimoni",
                           "ukunda", "vanga", "mwambao", "majoreni", "other"]

            if species_input not in valid_species:
                await send_text(
                    from_phone,
                    f"❌ Unknown species: {species_input}\n\n"
                    f"Valid: {', '.join(valid_species)}\n\n"
                    f"Try again: *CATCH tuna 45 kibuyuni*"
                )
                return

            if not weight_str.isdigit() or int(weight_str) <= 0:
                await send_text(
                    from_phone,
                    "❌ Invalid weight. Enter a number.\n\n"
                    "Example: *CATCH tuna 45 kibuyuni*"
                )
                return

            if site_input not in valid_sites:
                site_input = "other"

            weight_kg = float(weight_str)

            # Create catch draft
            from app.services.catch_draft_service import create_catch_draft
            draft = create_catch_draft(
                db=db,
                fisher_id=fisher.id,
                species=species_input,
                weight_kg=weight_kg,
                landing_site=site_input,
                channel="whatsapp",
            )

            # Get AI price suggestion grounded in real data
            price_hint = ""
            try:
                from app.services.price_intelligence_service import suggest_price
                suggestion = await suggest_price(db, species_input, weight_kg)
                price_hint = f"\n{suggestion}\n"
            except Exception as e:
                print(f"Price suggestion failed: {e}")

            await send_text(
                from_phone,
                f"✅ *Catch Recorded*\n\n"
                f"• Species: {species_input.title()}\n"
                f"• Weight: {weight_kg}kg\n"
                f"• Site: {site_input.title()}\n"
                f"• Draft: {draft.reference_number}\n"
                f"{price_hint}\n"
                f"💰 *What is your asking price per kg? (KES)*\n\n"
                f"Type just the number, e.g: *780*"
            )
            return

        await send_text(
            from_phone,
            "❌ Invalid format.\n\n"
            "Use: *CATCH species weight site*\n"
            "Example: *CATCH tuna 45 kibuyuni*"
        )
        return

    # ── CATCH SUBMISSION — Step 2: fisher provides asking price ───
    if text.isdigit() or (text.replace('.','',1).isdigit() and text.count('.') <= 1):
        from app.services.catch_draft_service import (
            get_pending_draft_for_fisher, set_asking_price
        )
        pending_draft = get_pending_draft_for_fisher(db, fisher.id)

        if pending_draft:
            price = float(text)
            if price <= 0 or price > 50000:
                await send_text(
                    from_phone,
                    "❌ Invalid price. Enter a price between 1 and 50,000 KES/kg."
                )
                return

            draft = set_asking_price(db, pending_draft.id, price)

            await send_text(
                from_phone,
                f"🐟 *Catch Submitted Successfully!*\n\n"
                f"• Draft: {draft.reference_number}\n"
                f"• Species: {draft.species.title()}\n"
                f"• Weight: {draft.weight_kg}kg\n"
                f"• Site: {draft.landing_site.title()}\n"
                f"• Your asking price: KES {price:,.0f}/kg\n\n"
                f"⏳ *Status: Pending Quality Inspection*\n\n"
                f"Our team will inspect your catch and set the\n"
                f"final market price. You'll be notified once\n"
                f"it's listed on the marketplace.\n\n"
                f"Asante {fisher_name}! 🌊\n"
                f"MarineCatch Africa"
            )
            return

    # ── MY PAYOUTS ────────────────────────────────────────────
    if text in ["payout", "payouts", "malipo", "pay"] or button_id == "fisher_payout":
        from app.models.order import Order

        orders = db.query(Order).filter(
            Order.fisherman_id == fisher.id
        ).all()

        order_ids = [o.id for o in orders]
        txns = db.query(PaymentTransaction).filter(
            PaymentTransaction.order_id.in_(order_ids)
        ).all() if order_ids else []

        total_paid = sum(
            t.supplier_amount or 0 for t in txns
            if t.payout_status == PayoutStatus.PAID
        )
        total_pending = sum(
            t.supplier_amount or 0 for t in txns
            if t.payout_status in [PayoutStatus.PENDING, PayoutStatus.PROCESSING]
        )

        last_paid_txn = sorted(
            [t for t in txns if t.payout_status == PayoutStatus.PAID],
            key=lambda x: x.created_at or datetime.min,
            reverse=True
        )

        last_date = last_paid_txn[0].created_at.strftime("%d %b %Y") \
            if last_paid_txn else "No payments yet"

        await send_text(
            from_phone,
            f"💚 *Malipo Yako — {fisher_name}*\n\n"
            f"• Jumla Iliyolipwa: KES {total_paid:,.0f}\n"
            f"• Inangoja: KES {total_pending:,.0f}\n"
            f"• Malipo ya Mwisho: {last_date}\n\n"
            f"Kwa maswali: +254707939810\n"
            f"MarineCatch Africa 🐟"
        )
        return

    # ── CHECK PRICES ──────────────────────────────────────────
    if text in ["prices", "bei", "price"] or button_id == "fisher_prices":
        from app.models.supplier_payment import SupplierPayment
        from sqlalchemy import func

        # Show average payout price by species from actual
        # supplier payments — what fishers actually get paid,
        # not the marketplace selling price.
        results = db.query(
            SupplierPayment.species,
            func.avg(SupplierPayment.purchase_amount_kes / SupplierPayment.quantity_kg).label('avg_price'),
        ).filter(
            SupplierPayment.species.isnot(None),
            SupplierPayment.quantity_kg > 0,
        ).group_by(SupplierPayment.species).all()

        if not results:
            # Fallback: use BMU historical average if no payout history yet
            from app.services.price_intelligence_service import suggest_price
            await send_text(
                from_phone,
                "Bado hatuna bei za hivi karibuni za malipo.\n\n"
                "Tuma samaki wako kwa *CATCH species weight site* "
                "kupata ushauri wa bei.\n\n"
                "Piga simu: +254707939810\n"
            )
            return

        lines = ["💰 *Bei Tunazolipa Wavuvi — MarineCatch*\n"]
        for species, avg_price in sorted(results, key=lambda x: x[0]):
            lines.append(f"• {species.title()}: ~KES {avg_price:,.0f}/kg")
        lines.append(
            "\n_Bei ya mwisho inategemea ukaguzi wa ubora._\n"
            "Maswali? +254707939810"
        )

        await send_text(from_phone, "\n".join(lines))
        return

    # ── SUPPORT ───────────────────────────────────────────────
    if text in ["support", "help", "msaada"]:
        await send_text(from_phone, whatsapp_menu.fisher_support_text())
        return

    # ── DEFAULT — AI FALLBACK (compliance-aware) ─────────────
    compliance_keywords = ["kra", "pin", "tax", "compliance", "verify",
                           "verified", "level", "member"]
    try:
        if any(kw in text for kw in compliance_keywords):
            from app.services.compliance_assistant_service import (
                answer_compliance_question
            )
            reply = await answer_compliance_question(db, fisher.id, text)
        else:
            from app.services.whatsapp_ai_service import get_ai_response
            reply = await get_ai_response(db, text)
        await send_text(from_phone, reply)
    except Exception as e:
        print(f"Fisher AI fallback failed: {e}")
        await send_text(
            from_phone,
            f"Samahani {fisher_name}, sikuelewa. 🤔\n\n"
            f"Type *MENU* kwa chaguo\n"
            f"Type *CATCH tuna 45 kibuyuni* kusajili samaki\n"
            f"Type *PAYOUT* kuona malipo\n"
            f"Type *PRICES* kuona bei\n\n"
            f"MarineCatch Africa 🐟"
        )

def _stock_labels(db, limit=8):
    """Species (and form) names of what is listed, for the menu."""
    from app.services.inventory_service import get_available_lots
    try:
        lots = get_available_lots(db, limit=50)
    except Exception as e:
        print(f"menu stock list failed: {e}")
        return []
    labels = []
    for lot in lots:
        name = lot.species.replace("_", " ").title() + _form_suffix(lot).replace(" (Whole)", "")
        if name not in labels:
            labels.append(name)
        if len(labels) >= limit:
            break
    return labels


def _form_suffix(lot) -> str:
    """' (Cubes)' for a lot, so buyers can tell forms of one species apart."""
    f = product_catalog.lot_form_label(lot)
    return f" ({f})" if f else ""


def _form_label(lot) -> str:
    f = product_catalog.lot_form_label(lot)
    return f"{f}: " if f else ""


def _order_example(species: str, lot, qty=20) -> str:
    """'tuna cubes 20' for a processed lot, 'tuna 20' for plain whole fish."""
    f = product_catalog.effective_form(lot)
    word = "" if f in ("", "whole_ungutted") else product_forms.order_word(f) + " "
    return f"{species} {word}{qty}"


async def route_buyer_message(
    db:         Session,
    from_phone: str,
    text:       str,
    button_id:  str,
    user,
):
    """Handle incoming messages from buyers and unknown users."""
    from app.services.inventory_service import get_available_lots
    from app.models.order import Order
    from app.models.user import User
    from app.models.inventory_lot import InventoryLot
    from app.services import whatsapp_pricing, pricing_service

    # ── MAIN MENU ─────────────────────────────────────────────
    if text in ["hi", "hello", "habari", "menu", "start", "help"]:
        await send_menu(
            phone=   from_phone,
            header=  "MarineCatch Africa 🐟",
            body=    whatsapp_menu.buyer_menu_body(_stock_labels(db)),
            footer=  "Fresh seafood from Kenya's coast",
            buttons=[
                {"id": "btn_fish",   "title": "View Fish 🐟"},
                {"id": "btn_orders", "title": "My Orders 📦"},
                {"id": "btn_support","title": "Support 💬"},
            ]
        )
        return

    # ── FISH AVAILABILITY ─────────────────────────────────────
    if text in ["fish", "samaki", "available", "stock"] or button_id == "btn_fish":
        lots = get_available_lots(db, limit=5)
        if not lots:
            await send_text(from_phone, whatsapp_menu.no_fish_text())
            return

        lines = ["*Available Seafood — MarineCatch Africa* 🐟\n"]
        for lot in lots:
            lines.append(
                f"• *{lot.species.title()}{_form_suffix(lot)}* — {lot.available_kg}kg\n"
                f"  {whatsapp_pricing.price_line(db, user, lot)} | {lot.landing_site.title()}\n"
                f"  Lot: {lot.lot_number}"
            )
        lines.append(whatsapp_menu.fish_invite(True))
        await send_text(from_phone, "\n".join(lines))
        return

    # ── SPECIES LOOKUP ────────────────────────────────────────
    # "tuna", "tuna cubes", "peeled prawns": a species, optionally a form, and
    # nothing else in the message.
    prod = product_catalog.parse_product(db, text)
    if prod.species and not prod.leftover and not any(c.isdigit() for c in text):
        species = prod.species
        lots = product_catalog.lots_in_forms(
            get_available_lots(db, species=species, limit=50), prod.forms)[:3]
        label = species.replace("_", " ").title()
        if not lots:
            await send_text(from_phone,
                f"{label} is not listed right now, but we can check sourcing.\n\n"
                f"Tell us how many kg and your town, for example: "
                f"*10kg {label.lower()} Nairobi*, and our team will reply here "
                f"{faq.REPLY_HOURS}.\n\n"
                f"Type FISH to see what is listed.")
            return

        lines = [f"*{label} Available* 🐟\n"]
        for lot in lots:
            lines.append(
                f"• {_form_label(lot)}{lot.available_kg}kg @ {whatsapp_pricing.price_line(db, user, lot)}\n"
                f"  Grade: {lot.grade} | {lot.condition.title()}\n"
                f"  Location: {lot.landing_site.title()}\n"
                f"  Lot: {lot.lot_number}"
            )
        lines.append(f"\nTo order: type *ORDER {_order_example(species, lots[0])}*")
        await send_text(from_phone, "\n".join(lines))
        return

    # ── ORDER STATUS ──────────────────────────────────────────
    if text.startswith("order status") or text.startswith("status"):
        parts = text.split()
        order_id = None
        for part in parts:
            if part.isdigit():
                order_id = int(part)
                break

        if not order_id:
            await send_text(from_phone,
                "To check order status:\n*ORDER STATUS 5*\n\nType MENU to go back.")
            return

        order = db.query(Order).filter(Order.id == order_id).first()
        if not order:
            await send_text(from_phone,
                f"Order #{order_id} not found.\nType MENU to go back.")
            return

        status_emoji = {
            "pending_payment": "⏳", "confirmed": "✅",
            "preparing": "🔧", "dispatched": "🚚",
            "delivered": "📦", "completed": "✅", "cancelled": "❌",
        }
        emoji = status_emoji.get(order.status.value, "📋")

        message = (
            f"{emoji} *Order #{order_id} Status*\n\n"
            f"• Species: {order.species.title()}\n"
            f"• Quantity: {order.quantity_kg}kg\n"
            f"• Amount: KES {order.total_kes:,.0f}\n"
            f"• Status: *{order.status.value.replace('_', ' ').title()}*\n"
        )
        if order.delivery_address:
            message += f"• Delivery: {order.delivery_address}\n"
        message += "\nType MENU to go back."
        await send_text(from_phone, message)
        return

    # ── ORDER PLACEMENT ───────────────────────────────────────
    if text.startswith("order ") and not text.startswith("order status"):
        want = product_catalog.parse_product(db, text[len("order "):], with_qty=True)
        if want.species and want.qty and want.qty > 0:
            species  = want.species
            quantity = int(want.qty) if float(want.qty).is_integer() else want.qty
            all_lots = get_available_lots(db, species=species, limit=50)
            lots     = product_catalog.lots_in_forms(all_lots, want.forms)
            label    = species.replace("_", " ").title()

            if not lots and all_lots and want.forms:
                have = product_catalog.forms_text(all_lots)
                asked = ", ".join(product_forms.label(f) for f in want.forms)
                await send_text(from_phone,
                    f"Sorry, no {label} ({asked}) available right now.\n"
                    f"We have {label}: {have}.\n\n"
                    "Type FISH to see what's available.")
                return
            if not lots:
                await send_text(from_phone,
                    f"Sorry, no {label} available.\n"
                    "Type FISH to see what's available.")
                return
            if not want.forms and len(product_catalog.forms_available(lots)) > 1:
                opts = "\n".join(
                    f"• *ORDER {species} {product_forms.order_word(f)} {quantity}* ({product_forms.label(f)})"
                    for f in product_catalog.forms_available(lots))
                await send_text(from_phone,
                    f"{label} comes in more than one form. Which one?\n\n{opts}")
                return

            lot       = lots[0]
            shown     = label + _form_suffix(lot)

            if quantity > lot.available_kg:
                await send_text(from_phone,
                    f"Only {lot.available_kg}kg available.\n"
                    f"Type: *ORDER {_order_example(species, lot, int(lot.available_kg))}*")
                return

            # Look up buyer's user account
            from app.models.user import User as UserModel
            clean_phone = from_phone.replace("+", "").replace(" ", "")
            buyer = db.query(UserModel).filter(
                UserModel.phone.contains(clean_phone[-9:])
            ).first()

            if not buyer:
                # Same total the website would quote (fees included)
                try:
                    q = pricing_service.build_quote(db, lot, float(quantity), None)
                    price_text = whatsapp_pricing.order_summary(q)
                except Exception:
                    price_text = f"• Total: KES {quantity * lot.selling_price_per_kg:,.0f}\n"
                await send_text(from_phone,
                    "📋 *Order Request Received*\n\n"
                    f"• Species: {shown}\n"
                    f"• Quantity: {quantity}kg\n"
                    f"{price_text}\n"
                    "You're not yet a registered MarineCatch buyer.\n"
                    "Our team will contact you within 30 minutes to\n"
                    "complete your order and registration.\n\n"
                    "Call: +254707939810\n"
                    f"Ref: {lot.lot_number}\n"
                    "MarineCatch Africa 🐟")
                return

            # Place the real order — reserves stock
            try:
                from app.services.order_service import place_order
                order = place_order(
                    db=               db,
                    buyer_id=         buyer.id,
                    lot_id=           lot.id,
                    quantity_kg=      float(quantity),
                    delivery_address= buyer.location or "To be confirmed",
                    notes=            "Order placed via WhatsApp",
                )

                # The price and total come from the order itself, so a
                # wholesale buyer sees the wholesale price they were charged.
                hint = ""
                if getattr(order, "price_tier", None) != "wholesale":
                    try:
                        hint = whatsapp_pricing.wholesale_hint(
                            pricing_service.build_quote(db, lot, float(quantity), buyer.id))
                    except Exception:
                        hint = ""
                await send_text(from_phone,
                    f"✅ *Order Confirmed!*\n\n"
                    f"• Order #{order.id}\n"
                    f"• Species: {shown}\n"
                    f"• Quantity: {quantity}kg\n"
                    f"{whatsapp_pricing.confirmation(order, hint)}"
                    f"• Location: {lot.landing_site.title()}\n\n"
                    f"Status: Pending Payment\n"
                    f"Our team will contact you to arrange payment\n"
                    f"and delivery.\n\n"
                    f"Ref: {lot.lot_number}\n"
                    f"MarineCatch Africa 🐟")
            except HTTPException as e:
                # A clear reason the buyer can act on (for example the stock
                # changed) is worth more than the generic apology.
                db.rollback()
                if e.status_code < 500 and isinstance(e.detail, str):
                    await send_text(from_phone,
                        f"Sorry, we couldn't place that order: {e.detail}\n\n"
                        "Type FISH to see what's available.")
                else:
                    await send_text(from_phone,
                        "Sorry, we couldn't complete your order right now.\n"
                        "Our team will contact you shortly.\n\n"
                        f"Ref: {lot.lot_number}\n"
                        "Call: +254707939810\n"
                        "MarineCatch Africa 🐟")
            except Exception as e:
                await send_text(from_phone,
                    "Sorry, we couldn't complete your order right now.\n"
                    "Our team will contact you shortly.\n\n"
                    f"Ref: {lot.lot_number}\n"
                    "Call: +254707939810\n"
                    "Email: sales@marinecatchafrica.com\n"
                    "MarineCatch Africa 🐟")
            return

        await send_text(from_phone,
            "To place an order:\n*ORDER species kg*\n\n"
            "Examples:\n• ORDER tuna 20\n• ORDER tuna cubes 5\n• ORDER prawns peeled 10\n\n"
            "Type FISH to see available species.")
        return

    # ── MY ORDERS ─────────────────────────────────────────────
    if text in ["my orders", "orders"] or button_id == "btn_orders":
        await send_text(from_phone,
            "📦 *Check Your Order Status*\n\n"
            "Type: *ORDER STATUS 1*\n(replace 1 with your order ID)\n\n"
            "No order ID? Contact: sales@marinecatchafrica.com\n\n"
            "Type MENU to go back.")
        return

    # ── PRICE INQUIRY ─────────────────────────────────────────
    if text.startswith("price") or text.startswith("bei"):
        want = product_catalog.parse_product(db, text.split(None, 1)[1] if " " in text else "")
        if want.species:
            species = want.species
            lots    = product_catalog.lots_in_forms(
                get_available_lots(db, species=species, limit=50), want.forms)[:1]
            if lots:
                lot = lots[0]
                await send_text(from_phone,
                    f"💰 *{species.replace('_', ' ').title()}{_form_suffix(lot)} Price*\n\n"
                    f"• Price: {whatsapp_pricing.price_line(db, user, lot)}\n"
                    f"• Available: {lot.available_kg}kg\n"
                    f"• Location: {lot.landing_site.title()}\n\n"
                    f"To order: *ORDER {_order_example(species, lot)}*")
            else:
                await send_text(from_phone,
                    f"No {species.replace('_', ' ').title()} available.\nType FISH for all species.")
            return

        await send_text(from_phone,
            "💰 *Price Inquiry*\n\nType: *PRICE species*\n\n"
            "Examples:\n• PRICE tuna\n• PRICE prawns\n\n"
            "Type FISH to see all available fish.")
        return

    # ── SUPPORT ───────────────────────────────────────────────
    if text in ["support", "help", "msaada"] or button_id == "btn_support":
        await send_text(from_phone, whatsapp_menu.support_text())
        return

    # ── QUESTIONS AND REQUESTS IN PLAIN WORDS ─────────────────
    # Approved FAQ answers, real stock when a species is named, and a saved
    # request for the team when we do not hold it. Anything else goes on to
    # the AI fallback below.
    try:
        from app.services import buyer_chat, sourcing_service, staff_alert, buyer_lang
        from app.models.whatsapp_message import WhatsAppMessage
        recent = [m.message_text for m in db.query(WhatsAppMessage)
                  .filter(WhatsAppMessage.phone_number == from_phone,
                          WhatsAppMessage.direction == "inbound")
                  .order_by(WhatsAppMessage.id.desc()).limit(6).all()
                  if m.message_text]
        lang = buyer_lang.resolve(text, recent[1:] if recent and recent[0] == text else recent)
        if await buyer_chat.handle_free_text(
                db, from_phone, text, user, send_text, get_available_lots,
                whatsapp_pricing.price_line, sourcing_service,
                notify=staff_alert.notify_new_request, lang=lang):
            return
    except Exception as e:
        db.rollback()
        print(f"buyer free-text handler failed: {e}")

    # ── DEFAULT — AI FALLBACK ─────────────────────────────────
    try:
        from app.services.whatsapp_ai_service import get_ai_response
        ai_reply = await get_ai_response(db, text)
        await send_text(from_phone, ai_reply)
    except Exception as e:
        print(f"AI fallback failed: {e}")
        await send_text(from_phone,
            "Sorry, I didn't understand that. 🤔\n\n"
            "Type *MENU* for options\n"
            "Type *FISH* to see available seafood\n"
            "Type *PRICE tuna* for price inquiry\n"
            "Type *ORDER tuna 20* to place an order\n\n"
            "MarineCatch Africa 🐟"
        )
# ── OUTBOUND NOTIFICATIONS ────────────────────────────────────────

@router.post("/notify/order-confirmed")
async def send_order_confirmed(
    payload:     OrderConfirmedNotification,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """Send order confirmation to buyer via WhatsApp."""
    result = await notify_order_confirmed(
        phone=       payload.phone,
        buyer_name=  payload.buyer_name,
        order_id=    payload.order_id,
        species=     payload.species,
        quantity_kg= payload.quantity_kg,
        total_kes=   payload.total_kes,
        reference=   payload.reference,
    )
    return {"success": True, "whatsapp_response": result}


@router.post("/notify/payment-received")
async def send_payment_received(
    payload:     PaymentNotification,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """Notify buyer that payment was received."""
    result = await notify_payment_received(
        phone=      payload.phone,
        buyer_name= payload.buyer_name,
        amount_kes= payload.amount_kes,
        reference=  payload.reference,
        order_id=   payload.order_id,
    )
    return {"success": True, "whatsapp_response": result}


@router.post("/notify/dispatched")
async def send_dispatched(
    payload:     DispatchNotification,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """Notify buyer that order has been dispatched."""
    result = await notify_order_dispatched(
        phone=               payload.phone,
        buyer_name=          payload.buyer_name,
        order_id=            payload.order_id,
        species=             payload.species,
        driver_name=         payload.driver_name,
        driver_phone=        payload.driver_phone,
        vehicle_reg=         payload.vehicle_reg,
        estimated_delivery=  payload.estimated_delivery,
    )
    return {"success": True, "whatsapp_response": result}


@router.post("/notify/fisher-payout")
async def send_fisher_payout(
    payload:     PayoutNotification,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """Notify fisher that payout has been initiated."""
    result = await notify_fisher_payout(
        phone=       payload.phone,
        fisher_name= payload.fisher_name,
        amount_kes=  payload.amount_kes,
        species=     payload.species,
        quantity_kg= payload.quantity_kg,
        reference=   payload.reference,
    )
    return {"success": True, "whatsapp_response": result}


@router.post("/notify/admin-alert")
async def send_admin_alert(
    payload:     AdminAlert,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """Send operational alert to admin."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    result = await notify_admin_alert(
        phone=   payload.phone,
        subject= payload.subject,
        details= payload.details,
    )
    return {"success": True, "whatsapp_response": result}


@router.post("/notify/cold-chain-breach")
async def send_cold_chain_alert(
    payload:     ColdChainAlert,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db),
):
    """Alert admin and driver of cold chain breach."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    result = await notify_cold_chain_breach(
        phone=        payload.phone,
        shipment_ref= payload.shipment_ref,
        temperature=  payload.temperature,
        threshold=    payload.threshold,
        driver_name=  payload.driver_name,
    )
    return {"success": True, "whatsapp_response": result}