"""
Plain-language part of the WhatsApp buyer chat.

Runs only after every fixed command (MENU, FISH, ORDER ..., PRICE ...) has
had its turn. It answers approved FAQs, shows real stock when someone asks
for a species we hold, and records everything else as a request for the team.

It never states a price, stock level or delivery time of its own. Stock and
prices come from the lots passed in; timing is always left to the team.
The collaborators (send, get_lots, price_line, the sourcing service) are
passed in so this can be tested without WhatsApp or a database.
"""
from app.services import buyer_faq as faq
from app.services import buyer_faq_sw as sw
from app.services import product_catalog as catalog
from app.services import product_forms as pf

ORDERABLE = {"tuna", "octopus", "prawns", "lobster", "snapper", "kingfish",
             "sardines", "crab", "rabbitfish", "parrotfish", "goatfish",
             "rockcod", "barracuda", "jack", "squid", "shark", "sea_cucumber"}

QUOTED_TOWNS = {t for t, _ in faq.DELIVERY_BY_TOWN}


def _ask_for(missing, lang="en"):
    if not missing:
        return ""
    if lang == "sw":
        return sw.ask_for(missing)
    return "\n\nTo help us, please reply with: " + ", ".join(missing) + "."


async def _alert(notify, req, created, kind, ss):
    """Tell staff about a NEW request (not about an update to an old one)."""
    if notify is None or not created:
        return
    try:
        await notify(kind, faq.summary(ss.analysis_from(req)), req.phone_number
                     if hasattr(req, "phone_number") else "")
    except Exception as e:
        print(f"staff alert hook failed: {e}")


async def handle_free_text(db, phone, text, user, send, get_lots, price_line, ss,
                           notify=None, lang="en"):
    """Returns True when the message was handled here. lang is 'en' or 'sw'."""
    a = faq.analyze(text)
    intent = faq.faq_intent(text)

    # A person asked for a person
    if intent == "human":
        req, created = ss.record_request(db, phone, "human_request", a, text, user)
        await _alert(notify, req, created, "human_request", ss)
        await send(phone, faq.faq_answer("human", "", lang))
        return True

    # A fish named in a request or question
    if a.species_key and a.looks_like_request:
        await _species_request(db, phone, text, user, a, send, get_lots,
                               price_line, ss, notify, lang)
        return True

    # Approved answers
    if intent:
        if intent == "delivery" and a.town and a.town not in QUOTED_TOWNS \
                and a.town != "nairobi":
            # A town or area we cannot quote from the list: the team confirms
            req, created = ss.record_request(db, phone, "delivery_query", a, text, user)
            await _alert(notify, req, created, "delivery_query", ss)
        await send(phone, faq.faq_answer(intent, text, lang))
        return True

    # Details sent after a request ("15 kg, Thika, next week")
    if a.has_details():
        req = ss.open_recent_sourcing(db, phone)
        if req is not None:
            req = ss.add_followup(db, req, a, text)
            summary = faq.summary(ss.analysis_from(req))
            if lang == "sw":
                msg = sw.CHAT_SW["added_followup"].format(
                    summary=summary, hours=sw.REPLY_HOURS_SW)
            else:
                msg = (f"Thanks, I've added that to your request ({summary}). "
                       f"Our team will reply here {faq.REPLY_HOURS}.")
            await send(phone, msg + _ask_for(ss.missing_for(req), lang))
            return True

    return False


async def _species_request(db, phone, text, user, a, send, get_lots, price_line, ss,
                           notify=None, lang="en"):
    key = a.species_key
    name = (a.species_text or key).title()

    if key == "kamba":
        req, created = ss.record_request(db, phone, "sourcing", a, text, user)
        await _alert(notify, req, created, "sourcing", ss)
        await send(phone, sw.CHAT_SW["kamba"] if lang == "sw" else
                   "Kamba can mean prawns or lobster. Which one do you "
                   "want? Reply PRAWNS or LOBSTER, with how many kg and "
                   "your town.")
        return

    all_lots = get_lots(db, species=key, limit=50)
    forms, _ = pf.find_forms(text)
    lots = catalog.lots_in_forms(all_lots, forms)
    if lots:
        total = sum(float(l.available_kg) for l in lots)
        T = sw.CHAT_SW
        hours = sw.REPLY_HOURS_SW if lang == "sw" else faq.REPLY_HOURS
        lines = [T["available_head"].format(name=name) if lang == "sw"
                 else f"*{name} available now* 🐟\n"]
        for lot in lots[:3]:
            form = catalog.lot_form_label(lot)
            if lang == "sw":
                lines.append(
                    f"• {form + ': ' if form else ''}{lot.available_kg}kg @ {price_line(db, user, lot)}\n"
                    + T["grade"].format(grade=lot.grade, condition=lot.condition.title()) + "\n"
                    + T["location"].format(site=lot.landing_site.title()) + "\n"
                    + T["lot"].format(lot=lot.lot_number))
            else:
                lines.append(
                    f"• {form + ': ' if form else ''}{lot.available_kg}kg @ {price_line(db, user, lot)}\n"
                    f"  Grade: {lot.grade} | {lot.condition.title()}\n"
                    f"  Location: {lot.landing_site.title()}\n"
                    f"  Lot: {lot.lot_number}")
        short = a.quantity_kg and a.quantity_kg > total
        if not short:
            f0 = catalog.effective_form(lots[0])
            word = "" if f0 in ("", "whole_ungutted") else pf.order_word(f0) + " "
            qty = int(a.quantity_kg) if a.quantity_kg else 20
            if lang == "sw":
                lines.append(T["to_order"].format(key=key, word=word, qty=qty))
            else:
                lines.append(f"\nTo order: type *ORDER {key} {word}{qty}*")
        else:
            req, created = ss.record_request(db, phone, "sourcing", a, text, user)
            await _alert(notify, req, created, "sourcing", ss)
            if short:
                if lang == "sw":
                    lines.append(T["short"].format(total=total, hours=hours))
                else:
                    lines.append(f"\nWe have {total:g}kg listed. For the rest, our "
                                 "team will check sourcing and reply here "
                                 f"{faq.REPLY_HOURS}. We cannot confirm it yet.")
            else:
                lines.append(T["confirm"].format(hours=hours) if lang == "sw" else
                             "\nOur team will confirm your order and reply "
                             f"here {faq.REPLY_HOURS}.")
        await send(phone, "\n".join(lines))
        return

    req, created = ss.record_request(db, phone, "sourcing", a, text, user)
    await _alert(notify, req, created, "sourcing", ss)
    what = name
    have = ""
    if forms and all_lots:
        what = f"{name} ({', '.join(pf.label(f) for f in forms)})"
        if lang == "sw":
            have = sw.CHAT_SW["have"].format(name=name, forms=catalog.forms_text(all_lots))
        else:
            have = f" We currently list {name} as: {catalog.forms_text(all_lots)}."
    if lang == "sw":
        hours = sw.REPLY_HOURS_SW
        head = (sw.CHAT_SW["not_listed"].format(what=what, have=have, hours=hours)
                if created else
                sw.CHAT_SW["not_listed_again"].format(name=name, hours=hours))
    else:
        head = (f"Thanks. {what} is not listed right now, so I've recorded your "
                "request for our team." + have + "\n\n"
                "I can't confirm availability, price or delivery time yet. Our "
                f"team will check sourcing and reply here {faq.REPLY_HOURS}."
                if created else
                f"Thanks, I've added that to your {name} request. Our team will "
                f"reply here {faq.REPLY_HOURS}.")
    await send(phone, head + _ask_for(ss.missing_for(req), lang))
