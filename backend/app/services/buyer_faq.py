"""
Approved answers and request reading for the WhatsApp buyer chat.

Pure functions, no database. Two jobs:

1. FAQ_TEXT holds the wording MarineCatch has approved for common questions
   (where we are, delivery charges, payment, trust, wholesale). Edit the text
   here and nowhere else. Anything not covered is NOT answered from guesses:
   the chat records the question and a person replies.

2. analyze() reads a free-text message and pulls out species, quantity, town,
   date wanted, product form and customer type, so a request for fish we do
   not list becomes a structured sourcing request.

Nothing here states a price, a stock level, a payment status or a delivery
time. Those come only from the backend.
"""
import re
from dataclasses import dataclass, field
from typing import List, Optional

REPLY_HOURS = "between 6am and 8pm"

# ── APPROVED TEXT ─────────────────────────────────────────────────

FAQ_TEXT = {
    "location": (
        "📍 *Where we are*\n\n"
        "MarineCatch Africa is based in Diani, Kwale County, on Kenya's "
        "south coast. We buy from small-scale fishers at coastal landing "
        "sites, inspect the catch at our cold storage, and ship it in "
        "coolers to customers in Nairobi and other towns.\n\n"
        "Orders for Nairobi travel from the coast, so our team confirms the "
        "delivery timing for each order.\n\n"
        "Type DELIVERY for delivery charges, or FISH to see what is "
        "available."
    ),
    "delivery_header": "🚚 *Delivery charges (paid by the buyer)*\n\n",
    "delivery_general": (
        "• Nairobi, within 10 km of the CBD: KES 350\n"
        "• Nairobi, beyond 10 km: priced to match a motorbike ride to your "
        "address; our team confirms\n"
        "• Mombasa: KES 300 to 700, depending on the area\n"
        "• Machakos: KES 600\n"
        "• Nanyuki: KES 1,000\n"
        "• Eldoret: KES 1,200\n"
        "• Kisumu: KES 1,200\n\n"
        "Other towns: tell us where and our team will confirm the charge.\n"
        "Delivery timing is confirmed by our team when you order."
    ),
    "payment": (
        "💳 *Payment*\n\n"
        "We take payment by M-Pesa. For larger or specially sourced orders "
        "we ask for a deposit before we buy or dispatch. Our team will tell "
        "you the exact terms before you pay.\n\n"
        "We only confirm an order as paid once the payment has actually "
        "reached us."
    ),
    "trust": (
        "✅ *How we work*\n\n"
        "Our seafood comes from small-scale fishers at coastal landing "
        "sites. Each catch is inspected at our cold storage before it is "
        "listed, and we only show stock that is actually available.\n\n"
        "If something is not available or has to be sourced, we tell you so "
        "plainly. To speak to a person, type HUMAN."
    ),
    "wholesale": (
        "🏷️ *Retail and wholesale prices*\n\n"
        "Retail prices are for individual buyers. Wholesale prices are for "
        "verified businesses such as hotels, restaurants and resellers, "
        "buying at least a minimum quantity per product and a minimum order "
        "value.\n\n"
        "To apply for wholesale, send us your business name and town, or "
        "type HUMAN."
    ),
    "b2b": (
        "🏨 *Hotels, restaurants and resellers*\n\n"
        "Yes, we supply businesses. Please tell us:\n"
        "• which species and product form\n"
        "• how many kg, and how often\n"
        "• your town\n\n"
        f"Our team will reply {REPLY_HOURS}."
    ),
    "visit": (
        "Visits and inspections are arranged by our team. Type HUMAN and "
        f"we will reply {REPLY_HOURS} to agree a time."
    ),
    "lead_time": (
        "We cannot give a reliable delivery or sourcing time in this chat "
        "yet. Our team confirms timing for each order. Tell us the species, "
        f"quantity and town, and we will reply {REPLY_HOURS}."
    ),
    "human": (
        "Thank you. I've passed your message to our team. They reply here "
        f"{REPLY_HOURS}."
    ),
}

# Towns we can quote, with the matching delivery line. Order matters: the
# first town found in the message wins.
DELIVERY_BY_TOWN = [
    ("mombasa",  "Mombasa: KES 300 to 700, depending on the area"),
    ("machakos", "Machakos: KES 600"),
    ("nanyuki",  "Nanyuki: KES 1,000"),
    ("eldoret",  "Eldoret: KES 1,200"),
    ("kisumu",   "Kisumu: KES 1,200"),
]

NAIROBI_AREAS = [
    "nairobi", "karen", "westlands", "kilimani", "lavington", "kileleshwa",
    "runda", "kasarani", "embakasi", "south b", "south c", "langata",
    "syokimau", "ruaka", "rongai", "ngong", "parklands", "roysambu",
    "donholm", "buruburu", "ruiru", "juja", "kitengela",
]

OTHER_TOWNS = [
    "thika", "kiambu", "athi river", "naivasha", "nakuru", "maasai mara",
    "kakamega", "lodwar", "voi", "kitui", "malindi", "diani", "ukunda",
    "mtwapa", "nyali", "kilifi", "watamu", "lamu", "nyeri", "meru", "embu",
    "kericho", "bungoma", "kitale", "narok", "kajiado", "garissa",
]

ALL_TOWNS = [t for t, _ in DELIVERY_BY_TOWN] + NAIROBI_AREAS + OTHER_TOWNS


def delivery_answer(town: Optional[str]) -> str:
    """Delivery text. A quoted town gets its own line first."""
    text = FAQ_TEXT["delivery_header"]
    if town:
        for key, line in DELIVERY_BY_TOWN:
            if town == key:
                return (text + f"{line}\n\nOur team confirms the exact "
                        "charge and timing when you order.")
        if town in NAIROBI_AREAS:
            return (text + "Nairobi: KES 350 within 10 km of the CBD. "
                    "Beyond that we price it to match a motorbike ride to "
                    f"your address, so please send your exact area and our "
                    f"team will confirm for {town.title()}.")
        return (text + f"We do not have a standard charge for "
                f"{town.title()} yet. Our team will confirm the charge and "
                f"timing and reply {REPLY_HOURS}.\n\n"
                "For reference, our standard charges are:\n"
                + FAQ_TEXT["delivery_general"])
    return text + FAQ_TEXT["delivery_general"]


# ── FAQ INTENT ────────────────────────────────────────────────────

_INTENT_WORDS = [
    ("human",     ["human", "agent", "speak to", "talk to", "call me",
                   "representative", "mtu", "kuongea"]),
    ("delivery",  ["deliver", "delivery", "ship ", "shipping", "transport",
                   "usafirishaji", "mnaleta", "mnasafirisha"]),
    ("payment",   ["deposit", "payment", "pay ", "paying", "mpesa", "m-pesa",
                   "cash on delivery", "malipo", "lipa", "pay on delivery"]),
    ("wholesale", ["wholesale", "retail price", "bulk price", "reseller"]),
    ("trust",     ["legit", "scam", "trust", "verify", "certified",
                   "registered", "genuine", "how do you source",
                   "where does your fish", "is it safe"]),
    ("b2b",       ["hotel", "restaurant", "supply us", "supply me", "every week",
                   "weekly", "catering", "caterer", "regular supply"]),
    ("visit",     ["visit", "inspect", "come and see", "tour"]),
    ("lead_time", ["how long", "lead time", "how soon", "how many days",
                   "when will", "muda gani"]),
    ("location",  ["where are you", "where r you", "where are u", "based",
                   "located", "your office", "your shop", "wapi", "mko wapi"]),
]


def faq_intent(text: str) -> Optional[str]:
    t = " " + (text or "").lower() + " "
    for intent, words in _INTENT_WORDS:
        if any(w in t for w in words):
            return intent
    return None


def faq_answer(intent: str, text: str = "") -> Optional[str]:
    if intent == "delivery":
        return delivery_answer(find_town(text))
    return FAQ_TEXT.get(intent)


# ── REQUEST READING ───────────────────────────────────────────────

# canonical key -> words people use (English, Kiswahili, local names)
SPECIES_ALIASES = {
    "tuna":       ["tuna", "yellowfin", "jodari"],
    "kingfish":   ["kingfish", "king fish", "nguru"],
    "octopus":    ["octopus", "pweza"],
    "squid":      ["squid", "calamari", "ngisi"],
    "prawns":     ["prawn", "prawns", "shrimp", "shrimps"],
    "lobster":    ["lobster", "lobsters", "kamba koche"],
    "kamba":      ["kamba"],  # prawns or lobster: a person must clarify
    "crab":       ["crab", "crabs", "kaa"],
    "snapper":    ["snapper", "red snapper", "changu"],
    "sardines":   ["sardine", "sardines"],
    "mackerel":   ["mackerel"],
    "shark":      ["shark", "papa"],
    "barracuda":  ["barracuda", "kolekole"],
    "rabbitfish": ["rabbitfish", "tafi"],
    "parrotfish": ["parrotfish", "kangu"],
    "goatfish":   ["goatfish", "mkundaji"],
    "rockcod":    ["rockcod", "rock cod", "grouper", "chewa"],
    "jack":       ["trevally", "jackfish"],
    "sea_cucumber": ["sea cucumber"],
    "tilapia":    ["tilapia"],
    "oysters":    ["oyster", "oysters"],
    "mussels":    ["mussel", "mussels"],
    "dorado":     ["dorado", "mahi mahi", "mahi-mahi"],
    "sailfish":   ["sailfish", "marlin"],
    "mullet":     ["mullet"],
}

PRODUCT_FORMS = ["whole", "gutted", "cleaned", "fillet", "fillets", "steak",
                 "steaks", "rings", "tentacles", "peeled", "headless",
                 "frozen", "fresh", "live", "smoked"]

CUSTOMER_WORDS = [
    ("hotel", "hotel"), ("restaurant", "restaurant"), ("caterer", "caterer"),
    ("catering", "caterer"), ("event", "event"), ("wedding", "event"),
    ("supermarket", "reseller"), ("reseller", "reseller"),
    ("retailer", "reseller"), ("for my family", "household"),
    ("for home", "household"), ("for my home", "household"),
]

_REQUEST_WORDS = [
    "have", "get", "need", "want", "looking", "source", "available",
    "stock", "buy", "order", "supply", "kilo", "kg", "price", "how much",
    "bei", "nataka", "ninataka", "mnayo", "kuna", "can you", "do you",
    "when", "?",
]

_QTY = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:kg|kgs|kilo|kilos|kilogram|kilograms)\b")
_NEEDED = re.compile(
    r"\b(today|tonight|tomorrow|kesho|leo|this weekend|weekend|this week|"
    r"next week|next month|wiki ijayo|monday|tuesday|wednesday|thursday|"
    r"friday|saturday|sunday|\d{1,2}(?:st|nd|rd|th)?\s+"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*|"
    r"\d{1,2}/\d{1,2}(?:/\d{2,4})?)\b")


@dataclass
class Analysis:
    species_key: Optional[str] = None
    species_text: Optional[str] = None
    quantity_kg: Optional[float] = None
    town: Optional[str] = None
    needed_by: Optional[str] = None
    forms: List[str] = field(default_factory=list)
    customer_type: Optional[str] = None
    looks_like_request: bool = False

    def has_details(self) -> bool:
        return bool(self.quantity_kg or self.town or self.needed_by or self.forms)


def _find_word(t: str, word: str) -> bool:
    return re.search(r"(?<![a-z])" + re.escape(word) + r"(?![a-z])", t) is not None


def find_town(text: str) -> Optional[str]:
    t = (text or "").lower()
    for town in ALL_TOWNS:
        if _find_word(t, town):
            return town
    return None


def analyze(text: str) -> Analysis:
    t = (text or "").lower()
    a = Analysis()

    best = None
    for key, words in SPECIES_ALIASES.items():
        for w in sorted(words, key=len, reverse=True):
            if _find_word(t, w):
                # prefer the longest matching alias ("red snapper" over "snapper")
                if best is None or len(w) > len(best[1]):
                    best = (key, w)
                break
    if best:
        a.species_key, a.species_text = best

    m = _QTY.search(t)
    if m:
        a.quantity_kg = float(m.group(1))
    a.town = find_town(t)
    n = _NEEDED.search(t)
    if n:
        a.needed_by = n.group(1)
    a.forms = [f for f in PRODUCT_FORMS if _find_word(t, f)]
    for word, kind in CUSTOMER_WORDS:
        if word in t:
            a.customer_type = kind
            break
    a.looks_like_request = any(w in t for w in _REQUEST_WORDS) or bool(m)
    return a


def missing_details(a: Analysis, have_species: bool = True) -> List[str]:
    """What to ask the buyer for, in the order a person would ask."""
    out = []
    if not have_species:
        out.append("which fish")
    if not a.quantity_kg:
        out.append("how many kg")
    if not a.forms:
        out.append("the form you want (whole, fillets, fresh or frozen)")
    if not a.town:
        out.append("your town or area")
    if not a.needed_by:
        out.append("the date you need it")
    return out


def summary(a: Analysis) -> str:
    bits = []
    if a.species_text:
        bits.append(a.species_text)
    if a.quantity_kg:
        bits.append(f"{a.quantity_kg:g}kg")
    if a.forms:
        bits.append("/".join(a.forms))
    if a.town:
        bits.append(a.town.title())
    if a.needed_by:
        bits.append(a.needed_by)
    return ", ".join(bits)
