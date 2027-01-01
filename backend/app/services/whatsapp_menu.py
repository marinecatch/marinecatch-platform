"""
Wording for the WhatsApp menus and the support reply, in one place, in English
and Kiswahili. Every function takes lang="en" or "sw" (see buyer_lang): the
menu follows the language the person writes in. Commands (ORDER, CATCH, MENU)
stay in English in both languages.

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
PHONE_LINES_SW = [
    "WhatsApp au simu: 0707939810",
    "Simu pekee: 0181238400",
    "Namba mbadala: 0798169857",
]
EMAILS = ["sales@marinecatchafrica.com", "finance@marinecatchafrica.com"]

# WhatsApp limits: button title 20 characters, header and footer 60, body 1024.
BUYER_BUTTONS = {
    "en": [("btn_fish", "View Fish 🐟"), ("btn_orders", "My Orders 📦"), ("btn_support", "Support 💬")],
    "sw": [("btn_fish", "Tazama Samaki 🐟"), ("btn_orders", "Oda Zangu 📦"), ("btn_support", "Msaada 💬")],
}
FISHER_BUTTONS = {
    "en": [("fisher_catch", "Log Catch 🐠"), ("fisher_payout", "My Payouts 💚"), ("fisher_prices", "Check Prices 💰")],
    "sw": [("fisher_catch", "Ingiza Samaki 🐠"), ("fisher_payout", "Malipo Yangu 💚"), ("fisher_prices", "Angalia Bei 💰")],
}
BUYER_FOOTER = {
    "en": "Fresh seafood from Kenya's coast",
    "sw": "Samaki wabichi kutoka pwani ya Kenya",
}
FISHER_FOOTER = {
    "en": "Powered by MarineCatch Africa",
    "sw": "Inaendeshwa na MarineCatch Africa",
}


def _lang(lang):
    return "sw" if lang == "sw" else "en"


def buttons(table, lang="en"):
    return [{"id": i, "title": t} for i, t in table[_lang(lang)]]


def _reply_hours(lang):
    if _lang(lang) == "sw":
        from app.services.buyer_faq_sw import REPLY_HOURS_SW
        return REPLY_HOURS_SW
    return faq.REPLY_HOURS


def _join_labels(labels, limit=6, lang="en"):
    labels = list(labels)
    shown = labels[:limit]
    text = ", ".join(shown)
    if len(labels) > limit:
        more = len(labels) - limit
        text += f" na {more} zaidi" if _lang(lang) == "sw" else f" and {more} more"
    return text


def buyer_menu_body(stock_labels, lang="en"):
    """Body of the buyer main menu. stock_labels: e.g. ['Mackerel', 'Tuna (Cubes)']."""
    if _lang(lang) == "sw":
        if stock_labels:
            stock = f"Tulionao sasa: {_join_labels(stock_labels, lang=lang)}.\n\n"
        else:
            stock = "Hakuna kilichoorodheshwa sasa hivi, lakini tunaweza kukutafutia.\n\n"
        return (
            "Karibu! " + stock +
            "Unatafuta kitu kingine? Andika unachohitaji na kilo ngapi "
            "(mfano: tuna cubes 5kg Nairobi) na timu yetu itakujibu."
        )[:1000]
    if stock_labels:
        stock = f"In stock now: {_join_labels(stock_labels)}.\n\n"
    else:
        stock = "Nothing is listed right now, but we can source for you.\n\n"
    return (
        "Welcome! " + stock +
        "Looking for something else? Just type what you need and how many kg "
        "(for example: tuna cubes 5kg Nairobi) and our team will get back to you."
    )[:1000]


def fish_header(lang="en"):
    if _lang(lang) == "sw":
        return "*Samaki Waliopo — MarineCatch Africa* 🐟\n"
    return "*Available Seafood — MarineCatch Africa* 🐟\n"


def fish_invite(has_lots, lang="en"):
    """Closing lines for the FISH reply."""
    if _lang(lang) == "sw":
        ask = ("Unahitaji kitu ambacho hakijaorodheshwa, au kilo zaidi ya tulizonazo? "
               "Andika unachohitaji na kilo ngapi (mfano: peeled prawns 10kg Nairobi). "
               f"Timu yetu itaangalia upatikanaji na kukujibu hapa {_reply_hours(lang)}.")
        if has_lots:
            return ("\nAndika jina la samaki kupata maelezo, au *ORDER tuna 20* kuagiza.\n\n"
                    + ask)
        return ask
    ask = ("Need something that is not listed, or more than we have? Type what "
           "you need and how many kg (for example: peeled prawns 10kg Nairobi). "
           f"Our team will check sourcing and reply here {faq.REPLY_HOURS}.")
    if has_lots:
        return ("\nType a species name for details, or *ORDER tuna 20* to order.\n\n"
                + ask)
    return ask


def no_fish_text(lang="en"):
    if _lang(lang) == "sw":
        return ("Hakuna kilichoorodheshwa sasa hivi.\n\n" + fish_invite(False, lang)
                + "\n\nAndika MENU kurudi.")
    return ("Nothing is listed right now.\n\n" + fish_invite(False)
            + "\n\nType MENU to go back.")


def support_text(lang="en"):
    if _lang(lang) == "sw":
        return ("📞 *Msaada — MarineCatch Africa*\n\n"
                + "\n".join(PHONE_LINES_SW) + "\n\n"
                + "\n".join(f"{k}: {e}" for k, e in zip(("Oda", "Fedha"), EMAILS))
                + "\n\nJumatatu-Jumamosi, 6am-8pm EAT\n\nAndika MENU kurudi.")
    return ("📞 *MarineCatch Africa Support*\n\n"
            + "\n".join(PHONE_LINES) + "\n\n"
            + "\n".join(f"{k}: {e}" for k, e in zip(("Orders", "Finance"), EMAILS))
            + "\n\nMon-Sat, 6am-8pm EAT\n\nType MENU to return.")


def my_orders_text(lang="en"):
    if _lang(lang) == "sw":
        return ("📦 *Angalia Hali ya Oda Yako*\n\n"
                "Andika: *ORDER STATUS 1*\n(badilisha 1 na namba ya oda yako)\n\n"
                "Huna namba ya oda? Wasiliana: sales@marinecatchafrica.com\n\n"
                "Andika MENU kurudi.")
    return ("📦 *Check Your Order Status*\n\n"
            "Type: *ORDER STATUS 1*\n(replace 1 with your order ID)\n\n"
            "No order ID? Contact: sales@marinecatchafrica.com\n\n"
            "Type MENU to go back.")


def fisher_header(name, lang="en"):
    return (f"Habari {name}! 🐟" if _lang(lang) == "sw" else f"Hello {name}! 🐟")


def fisher_menu_body(lang="en"):
    if _lang(lang) == "sw":
        return ("MarineCatch Africa\nChagua chaguo lako, au andika unachohitaji "
                "(kwa mfano: bei ya pweza, au swali lolote) na tutakujibu.")
    return ("MarineCatch Africa\nChoose an option, or type what you need "
            "(for example: octopus price, or any question) and we will reply.")


def fisher_support_text(lang="en"):
    if _lang(lang) == "sw":
        return ("📞 *Msaada — MarineCatch Africa*\n\n"
                + "\n".join(PHONE_LINES_SW) + "\n"
                + "Email: info@marinecatchafrica.com\n\n"
                "Saa za kazi: Jumatatu-Jumamosi, 6am-8pm\n\n"
                "Andika swali lako hapa wakati wowote, tutakujibu.\n"
                "Andika MENU kurudi kwenye menyu.")
    return ("📞 *Support — MarineCatch Africa*\n\n"
            + "\n".join(PHONE_LINES) + "\n"
            + "Email: info@marinecatchafrica.com\n\n"
            "Hours: Mon-Sat, 6am-8pm\n\n"
            "Type your question here any time and we will reply.\n"
            "Type MENU to go back to the menu.")


def log_catch_text(lang="en"):
    if _lang(lang) == "sw":
        return ("🎣 *Ingiza Samaki Uliovua*\n\n"
                "Andika maelezo ya samaki wako:\n\n"
                "*CATCH aina uzito eneo*\n\n"
                "Mifano:\n"
                "• CATCH tuna 45 kibuyuni\n"
                "• CATCH octopus 20 shimoni\n"
                "• CATCH prawns 30 kinondo\n\n"
                "Maeneo: kibuyuni, kinondo, shimoni, ukunda, vanga\n\n"
                "Andika MENU kurudi.")
    return ("🎣 *Log Your Catch*\n\n"
            "Type your catch details:\n\n"
            "*CATCH species weight site*\n\n"
            "Examples:\n"
            "• CATCH tuna 45 kibuyuni\n"
            "• CATCH octopus 20 shimoni\n"
            "• CATCH prawns 30 kinondo\n\n"
            "Available sites: kibuyuni, kinondo, shimoni, ukunda, vanga\n\n"
            "Type MENU to go back.")


def payouts_text(name, paid, pending, last_date, lang="en"):
    if _lang(lang) == "sw":
        return (f"💚 *Malipo Yako — {name}*\n\n"
                f"• Jumla Iliyolipwa: KES {paid:,.0f}\n"
                f"• Inangoja: KES {pending:,.0f}\n"
                f"• Malipo ya Mwisho: {last_date}\n\n"
                "Kwa maswali: +254707939810\n"
                "MarineCatch Africa 🐟")
    return (f"💚 *Your Payouts — {name}*\n\n"
            f"• Total paid: KES {paid:,.0f}\n"
            f"• Pending: KES {pending:,.0f}\n"
            f"• Last payment: {last_date}\n\n"
            "Questions: +254707939810\n"
            "MarineCatch Africa 🐟")


def no_payments_yet(lang="en"):
    return "Hakuna malipo bado" if _lang(lang) == "sw" else "No payments yet"


def prices_header(lang="en"):
    if _lang(lang) == "sw":
        return "💰 *Bei Tunazolipa Wavuvi — MarineCatch*\n"
    return "💰 *Prices We Pay Fishers — MarineCatch*\n"


def prices_footer(lang="en"):
    if _lang(lang) == "sw":
        return ("\n_Bei ya mwisho inategemea ukaguzi wa ubora._\n"
                "Maswali? +254707939810")
    return ("\n_The final price depends on the quality inspection._\n"
            "Questions? +254707939810")


def no_prices_text(lang="en"):
    if _lang(lang) == "sw":
        return ("Bado hatuna bei za hivi karibuni za malipo.\n\n"
                "Tuma samaki wako kwa *CATCH species weight site* "
                "kupata ushauri wa bei.\n\n"
                "Piga simu: +254707939810\n")
    return ("We do not have recent payout prices yet.\n\n"
            "Send your catch with *CATCH species weight site* "
            "to get a price suggestion.\n\n"
            "Call: +254707939810\n")


def fisher_fallback(name, lang="en"):
    if _lang(lang) == "sw":
        return (f"Samahani {name}, sikuelewa. 🤔\n\n"
                "Andika *MENU* kupata chaguo\n"
                "Andika *CATCH tuna 45 kibuyuni* kusajili samaki\n"
                "Andika *PAYOUT* kuona malipo\n"
                "Andika *PRICES* kuona bei\n\n"
                "MarineCatch Africa 🐟")
    return (f"Sorry {name}, I did not understand. 🤔\n\n"
            "Type *MENU* for the options\n"
            "Type *CATCH tuna 45 kibuyuni* to register a catch\n"
            "Type *PAYOUT* to see your payouts\n"
            "Type *PRICES* to see prices\n\n"
            "MarineCatch Africa 🐟")
