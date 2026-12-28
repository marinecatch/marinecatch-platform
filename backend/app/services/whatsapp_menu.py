"""
Wording for the WhatsApp menus and the support reply, in one place.

The menus show what is in stock and always invite the person to type what
they need, so a buyer who wants something we do not list is never left at a
dead end. Pure text, no database.
"""
from app.services import buyer_faq as faq

# WhatsApp (and calls) first, then the calls-only line, then the alternate.
# To drop a number, delete its line here.
PHONE_LINES = [
    "WhatsApp or call: 0707939810",
    "Calls only: 0181238400",
    "Alternative: 0798169857",
]
EMAILS = ["sales@marinecatchafrica.com", "finance@marinecatchafrica.com"]


def _join_labels(labels, limit=6):
    labels = list(labels)
    shown = labels[:limit]
    text = ", ".join(shown)
    if len(labels) > limit:
        text += f" and {len(labels) - limit} more"
    return text


def buyer_menu_body(stock_labels):
    """Body of the buyer main menu. stock_labels: e.g. ['Mackerel', 'Tuna (Cubes)']."""
    if stock_labels:
        stock = f"In stock now: {_join_labels(stock_labels)}.\n\n"
    else:
        stock = "Nothing is listed right now, but we can source for you.\n\n"
    return (
        "Welcome! " + stock +
        "Looking for something else? Just type what you need and how many kg "
        "(for example: tuna cubes 5kg Nairobi) and our team will get back to you."
    )[:1000]


def fish_invite(has_lots):
    """Closing lines for the FISH reply."""
    ask = ("Need something that is not listed, or more than we have? Type what "
           "you need and how many kg (for example: peeled prawns 10kg Nairobi). "
           f"Our team will check sourcing and reply here {faq.REPLY_HOURS}.")
    if has_lots:
        return ("\nType a species name for details, or *ORDER tuna 20* to order.\n\n"
                + ask)
    return ask


def no_fish_text():
    return ("Nothing is listed right now.\n\n" + fish_invite(False)
            + "\n\nType MENU to go back.")


def support_text():
    return ("📞 *MarineCatch Africa Support*\n\n"
            + "\n".join(PHONE_LINES) + "\n\n"
            + "\n".join(f"{k}: {e}" for k, e in zip(("Orders", "Finance"), EMAILS))
            + "\n\nMon-Sat, 6am-8pm EAT\n\nType MENU to return.")


def fisher_menu_body():
    return ("MarineCatch Africa\nChagua chaguo lako, au andika unachohitaji "
            "(kwa mfano: bei ya pweza, au swali lolote) na tutakujibu.")


def fisher_support_text():
    return ("📞 *Msaada — MarineCatch Africa*\n\n"
            + "\n".join(PHONE_LINES) + "\n"
            + "Email: info@marinecatchafrica.com\n\n"
            "Saa za kazi: Jumatatu-Jumamosi, 6am-8pm\n\n"
            "Andika swali lako hapa wakati wowote, tutakujibu.\n"
            "Type MENU kurudi kwenye menyu.")
