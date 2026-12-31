"""
Kiswahili versions of the approved buyer answers (see buyer_faq.py for English).

Same rule as English: no prices, stock levels, payment status or delivery times
are stated here. Commands stay in English (FISH, DELIVERY, HUMAN, ORDER) because
that is what the chat understands.

Review note: written for coastal and Nairobi everyday Kiswahili. Have a native
speaker on the team read it once and adjust the wording; only edit the text.
"""
from app.services import payment_terms

REPLY_HOURS_SW = "kuanzia 6am hadi 8pm"

FAQ_TEXT_SW = {
    "location": (
        "📍 *Tulipo*\n\n"
        "MarineCatch Africa iko Diani, Kaunti ya Kwale, pwani ya kusini ya "
        "Kenya. Tunanunua samaki kutoka kwa wavuvi wadogo kwenye vituo vya "
        "kutua samaki pwani, tunakagua samaki kwenye hifadhi yetu ya baridi, "
        "kisha tunawasafirisha kwa coolers hadi kwa wateja Nairobi na miji "
        "mingine.\n\n"
        "Oda za Nairobi husafiri kutoka pwani, kwa hivyo timu yetu "
        "hukuthibitishia muda wa kufikishiwa kwa kila oda.\n\n"
        "Andika DELIVERY kuona gharama za usafirishaji, au FISH kuona samaki "
        "waliopo."
    ),
    "delivery_header": "🚚 *Gharama za usafirishaji (hulipwa na mnunuzi)*\n\n",
    "delivery_general": (
        "• Nairobi, ndani ya kilomita 10 kutoka CBD: KES 350\n"
        "• Nairobi, zaidi ya kilomita 10: bei hulingana na nauli ya pikipiki "
        "hadi mahali ulipo; timu yetu inakuthibitishia\n"
        "• Mombasa: KES 300 hadi 700, kulingana na eneo\n"
        "• Machakos: KES 600\n"
        "• Nanyuki: KES 1,000\n"
        "• Eldoret: KES 1,200\n"
        "• Kisumu: KES 1,200\n\n"
        "Miji mingine: tuambie uko wapi na timu yetu itakuthibitishia "
        "gharama.\n"
        "Muda wa kufikishiwa huthibitishwa na timu yetu unapoagiza."
    ),
    "trust": (
        "✅ *Jinsi tunavyofanya kazi*\n\n"
        "Samaki wetu wanatoka kwa wavuvi wadogo kwenye vituo vya kutua "
        "samaki pwani. Kila samaki hukaguliwa kwenye hifadhi yetu ya baridi "
        "kabla ya kuorodheshwa, na tunaonyesha tu samaki waliopo kweli.\n\n"
        "Ikiwa kitu hakipatikani au kinahitaji kutafutwa, tunakuambia wazi. "
        "Kuongea na mtu, andika HUMAN."
    ),
    "wholesale": (
        "🏷️ *Bei za rejareja na jumla*\n\n"
        "Bei za rejareja ni kwa wanunuzi binafsi. Bei za jumla ni kwa "
        "biashara zilizothibitishwa kama hoteli, migahawa na wauzaji "
        "wanaonunua kiasi cha chini kwa kila bidhaa na thamani ya chini ya "
        "oda.\n\n"
        "Ili kuomba bei za jumla, tutumie jina la biashara yako na mji, au "
        "andika HUMAN."
    ),
    "b2b": (
        "🏨 *Hoteli, migahawa na wauzaji*\n\n"
        "Ndiyo, tunasambaza kwa biashara. Tafadhali tuambie:\n"
        "• samaki gani na umbo la bidhaa\n"
        "• kilo ngapi, na mara ngapi\n"
        "• mji wako\n\n"
        f"Timu yetu itakujibu {REPLY_HOURS_SW}."
    ),
    "visit": (
        "Ziara na ukaguzi hupangwa na timu yetu. Andika HUMAN nasi "
        f"tutakujibu {REPLY_HOURS_SW} ili kukubaliana wakati."
    ),
    "lead_time": (
        "Bado hatuwezi kutoa muda wa uhakika wa kufikisha au kutafuta "
        "samaki kwenye mazungumzo haya. Timu yetu huthibitisha muda kwa kila "
        "oda. Tuambie samaki, kiasi na mji, nasi tutakujibu "
        f"{REPLY_HOURS_SW}."
    ),
    "human": (
        "Asante. Nimepeleka ujumbe wako kwa timu yetu. Wanajibu hapa hapa "
        f"{REPLY_HOURS_SW}."
    ),
}


def payment_text():
    limit, pct = payment_terms.get_limits()
    return (
        "💳 *Malipo*\n\n"
        "Tunapokea malipo kupitia M-Pesa.\n\n"
        f"• Oda hadi KES {limit:,} zinaweza kulipwa wakati wa kupokea.\n"
        "• Oda kubwa zaidi hulipwa kwa ukamilifu mapema, unapoagiza.\n"
        f"• Kwa oda zinazotafutwa maalum au oda kubwa sana, timu yetu "
        f"inaweza kuomba amana ya {pct}% kabla hatujanunua au kusafirisha, na "
        "salio hulipwa kabla ya kufikishiwa. Tutakuambia kiasi kamili kabla "
        "hujalipa.\n\n"
        "Tunathibitisha oda kuwa imelipwa tu baada ya malipo kutufikia kweli."
    )


DELIVERY_BY_TOWN_SW = {
    "mombasa":  "Mombasa: KES 300 hadi 700, kulingana na eneo",
    "machakos": "Machakos: KES 600",
    "nanyuki":  "Nanyuki: KES 1,000",
    "eldoret":  "Eldoret: KES 1,200",
    "kisumu":   "Kisumu: KES 1,200",
}


def delivery_answer(town, nairobi_areas, delivery_by_town):
    text = FAQ_TEXT_SW["delivery_header"]
    if town:
        for key, _ in delivery_by_town:
            if town == key:
                return (text + f"{DELIVERY_BY_TOWN_SW[key]}\n\nTimu yetu "
                        "inakuthibitishia gharama kamili na muda unapoagiza.")
        if town in nairobi_areas:
            return (text + "Nairobi: KES 350 ndani ya kilomita 10 kutoka CBD. "
                    "Zaidi ya hapo, bei hulingana na nauli ya pikipiki hadi "
                    "mahali ulipo, kwa hivyo tafadhali tutumie eneo lako kamili "
                    f"na timu yetu itakuthibitishia kwa {town.title()}.")
        return (text + f"Bado hatuna gharama ya kawaida ya {town.title()}. "
                f"Timu yetu itathibitisha gharama na muda, na itakujibu "
                f"{REPLY_HOURS_SW}.\n\nKwa marejeo, gharama zetu za kawaida ni:\n"
                + FAQ_TEXT_SW["delivery_general"])
    return text + FAQ_TEXT_SW["delivery_general"]


# labels the buyer is asked for (English label from sourcing_service -> Kiswahili)
ASK_SW = {
    "how many kg": "kilo ngapi",
    "the form you want (whole, fillets, fresh or frozen)":
        "umbo unalotaka (mzima, minofu, vipande, fresh au waliogandishwa)",
    "your town or area": "mji au eneo lako",
    "the date you need it": "tarehe unayotaka",
}


def ask_for(missing):
    if not missing:
        return ""
    return ("\n\nIli kukusaidia, tafadhali jibu na: "
            + ", ".join(ASK_SW.get(m, m) for m in missing) + ".")


CHAT_SW = {
    "added_followup": ("Asante, nimeongeza hayo kwenye ombi lako ({summary}). "
                       "Timu yetu itakujibu hapa {hours}."),
    "kamba": ("Kamba inaweza kumaanisha prawns au lobster. Unataka ipi? "
              "Jibu PRAWNS au LOBSTER, pamoja na kilo ngapi na mji wako."),
    "available_head": "*{name} waliopo sasa* 🐟\n",
    "grade": "  Daraja: {grade} | {condition}",
    "location": "  Mahali: {site}",
    "lot": "  Lot: {lot}",
    "to_order": "\nKuagiza, andika *ORDER {key} {word}{qty}*",
    "short": ("\nTuna {total:g}kg zilizoorodheshwa. Kwa zilizobaki, timu yetu "
              "itaangalia upatikanaji na kukujibu hapa {hours}. Bado "
              "hatuwezi kuthibitisha."),
    "confirm": "\nTimu yetu itathibitisha oda yako na kukujibu hapa {hours}.",
    "not_listed": ("Asante. {what} haipo kwenye orodha kwa sasa, kwa hivyo "
                   "nimerekodi ombi lako kwa timu yetu.{have}\n\n"
                   "Siwezi kuthibitisha upatikanaji, bei wala muda wa kufikisha "
                   "bado. Timu yetu itaangalia upatikanaji na kukujibu hapa "
                   "{hours}."),
    "not_listed_again": ("Asante, nimeongeza hayo kwenye ombi lako la {name}. "
                         "Timu yetu itakujibu hapa {hours}."),
    "have": " Kwa sasa tunaorodhesha {name} kama: {forms}.",
}
