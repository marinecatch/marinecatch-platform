"""
Which species and product forms the WhatsApp flows understand.

Species come from the lots we actually hold plus the built-in names and the
words buyers use (English and Kiswahili), so a new species works as soon as a
lot is listed for it, with no code change. Forms come from product_forms.
"""
import re
from dataclasses import dataclass, field
from typing import List, Optional

from app.services import buyer_faq as faq
from app.services import product_forms as pf

BASE_SPECIES = {
    "tuna", "octopus", "prawns", "lobster", "snapper", "kingfish", "sardines",
    "crab", "rabbitfish", "parrotfish", "goatfish", "rockcod", "barracuda",
    "jack", "squid", "shark", "sea_cucumber",
}


def effective_form(lot) -> str:
    """The form the buyer receives: processed form when set, else landing form."""
    f = getattr(lot, "processed_form", None) or getattr(lot, "product_form", None)
    return getattr(f, "value", f) or ""


def lot_form_label(lot) -> str:
    f = effective_form(lot)
    return pf.label(f) if f else ""


def lots_in_forms(lots, forms) -> list:
    if not forms:
        return list(lots)
    return [l for l in lots if effective_form(l) in forms]


def forms_available(lots) -> List[str]:
    seen = []
    for l in lots:
        f = effective_form(l)
        if f and f not in seen:
            seen.append(f)
    return seen


def forms_text(lots) -> str:
    return ", ".join(pf.label(f) for f in forms_available(lots))


def stocked_species(db) -> set:
    try:
        from app.models.inventory_lot import InventoryLot
        rows = (db.query(InventoryLot.species)
                  .filter(InventoryLot.is_active == True)  # noqa: E712
                  .distinct().all())
        return {r[0] for r in rows if r and r[0]}
    except Exception:
        return set()


def known_species(db) -> set:
    keys = set(BASE_SPECIES) | {k for k in faq.SPECIES_ALIASES if k != "kamba"}
    return keys | stocked_species(db)


def _species_words(db):
    words = []
    for key, ws in faq.SPECIES_ALIASES.items():
        if key == "kamba":
            continue
        words += [(w, key) for w in ws]
    for key in known_species(db):
        words.append((key, key))
        if "_" in key:
            words.append((key.replace("_", " "), key))
    return sorted(words, key=lambda x: len(x[0]), reverse=True)


def _has(text, word):
    return re.search(r"(?<![a-z0-9_])" + re.escape(word) + r"(?![a-z0-9_])", text)


def find_species(db, text: str) -> Optional[str]:
    t = (text or "").lower()
    for word, key in _species_words(db):
        if _has(t, word):
            return key
    return None


@dataclass
class Product:
    species: Optional[str] = None
    forms: List[str] = field(default_factory=list)
    qty: Optional[float] = None
    leftover: str = ""


_QTY = re.compile(r"(\d+(?:\.\d+)?)\s*(?:kgs?|kilos?|kilograms?)?\b")


def parse_product(db, text: str, with_qty: bool = False) -> Product:
    """Species, forms and optionally a quantity from a short phrase such as
    'tuna cubes 5' or '5kg peeled prawns'. `leftover` is whatever is left once
    those are removed, so callers can tell a plain lookup from other text."""
    t = (text or "").lower().strip()
    p = Product()
    if with_qty:
        m = None
        for m in _QTY.finditer(t):
            pass
        if m:
            p.qty = float(m.group(1))
            t = t[:m.start()] + " " + t[m.end():]
    forms, rest = pf.find_forms(t)
    p.forms = forms
    for word, key in _species_words(db):
        m = _has(rest, word)
        if m:
            p.species = key
            rest = rest[:m.start()] + " " * (m.end() - m.start()) + rest[m.end():]
            break
    p.leftover = re.sub(r"[^a-z0-9]+", " ", rest).strip()
    # species words picked up before forms (e.g. "tuna") must not hide a form
    # that was named inside them; nothing to do, find_forms ran first.
    if not p.species:
        p.species = find_species(db, text)
    return p
