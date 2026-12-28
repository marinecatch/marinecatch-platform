"""
Product forms: one place for the display label, the word a buyer types in an
ORDER command, and the words buyers use for each form.

The values match the `ProductForm` enum in models/inventory_lot.py. Pure data
and helpers, no database, so the chat code and the tests can use it freely.
"""
import re
from typing import Dict, List, Tuple

# value, label, word used in "ORDER tuna <word> 5", words buyers use
FORMS: List[Tuple[str, str, str, List[str]]] = [
    ("whole_ungutted", "Whole", "ungutted", ["whole ungutted", "ungutted"]),
    ("whole_gutted", "Whole, gutted", "gutted", ["whole gutted", "gutted", "cleaned", "whole cleaned"]),
    ("headed_gutted", "Headed & gutted", "headed", ["headed and gutted", "headed gutted", "headed & gutted", "head off", "h&g"]),
    ("fillet", "Fillet", "fillet", ["fillet", "fillets", "filet", "filets"]),
    ("fillet_skinless", "Fillet, skinless", "skinless", ["skinless fillet", "skinless fillets", "skinless"]),
    ("steaks", "Steaks", "steaks", ["steak", "steaks"]),
    ("loins", "Loins", "loins", ["loin", "loins"]),
    ("slices", "Slices", "slices", ["slice", "slices", "sliced"]),
    ("cubes", "Cubes", "cubes", ["cube", "cubes", "cubed", "diced"]),
    ("portions", "Portions", "portions", ["portion", "portions", "portioned"]),
    ("butterflied", "Butterflied", "butterflied", ["butterfly", "butterflied"]),
    ("rings", "Rings", "rings", ["ring", "rings", "calamari rings", "squid rings"]),
    ("tubes", "Tubes", "tubes", ["tube", "tubes", "calamari tubes", "squid tubes"]),
    ("tentacles", "Tentacles", "tentacles", ["tentacle", "tentacles"]),
    ("tails", "Tails", "tails", ["tail", "tails", "lobster tail", "lobster tails"]),
    ("headless", "Headless, shell-on", "headless", ["headless", "heads off", "headless shell on"]),
    ("peeled_deveined", "Peeled, headless & deveined", "peeled",
     ["peeled and deveined", "peeled & deveined", "peeled deveined", "peeled, headless and deveined",
      "peeled headless and deveined", "headless peeled and deveined", "headless peeled deveined",
      "p&d", "pd", "pnd"]),
    ("peeled_deveined_tail_on", "Peeled & deveined, tail-on", "tailon",
     ["peeled deveined tail on", "peeled and deveined tail on", "peeled tail on", "tail on", "tail-on"]),
    ("meat", "Meat", "meat", ["meat", "crab meat", "lobster meat", "shucked"]),
    ("claws", "Claws", "claws", ["claw", "claws"]),
    ("half_shell", "Half shell", "halfshell", ["half shell", "half-shell"]),
    ("roe", "Roe", "roe", ["roe", "fish roe"]),
    ("dried", "Dried", "dried", ["dried"]),
    ("smoked", "Smoked", "smoked", ["smoked"]),
    ("salted", "Salted", "salted", ["salted"]),
    ("minced", "Minced", "minced", ["minced", "mince"]),
    ("live", "Live", "live", ["live", "alive"]),
    ("other", "Other", "other", []),
]

LABELS: Dict[str, str] = {v: label for v, label, _, _ in FORMS}
ORDER_WORD: Dict[str, str] = {v: w for v, _, w, _ in FORMS}
WORD_TO_VALUE: Dict[str, str] = {w: v for v, _, w, _ in FORMS}

# a word that names several forms ("whole" = gutted or not, "fillets" = with
# or without skin, "peeled" = tail-on or not)
GROUP_ALIASES: Dict[str, List[str]] = {
    "whole": ["whole_ungutted", "whole_gutted"],
    "fillet": ["fillet", "fillet_skinless"],
    "fillets": ["fillet", "fillet_skinless"],
    "filet": ["fillet", "fillet_skinless"],
    "filets": ["fillet", "fillet_skinless"],
    "peeled": ["peeled_deveined", "peeled_deveined_tail_on"],
}

_ALIASES: Dict[str, List[str]] = {}
for _value, _label, _word, _words in FORMS:
    _ALIASES[_word] = [_value]
    for _w in _words:
        _ALIASES[_w] = [_value]
_ALIASES.update(GROUP_ALIASES)

# longest phrase first so "peeled and deveined" wins over "peeled"
_SORTED = sorted(_ALIASES, key=len, reverse=True)

# Words that are safe to read as a form inside ordinary chat. Words like
# "ring", "tail", "meat", "live" are left out because they appear in other
# sentences ("ring me", "where do you live").
CHAT_WORDS = [
    "whole", "gutted", "cleaned", "fillet", "fillets", "steak", "steaks",
    "loin", "loins", "slices", "cubes", "portions", "butterflied", "rings",
    "tubes", "tentacles", "tails", "peeled", "deveined", "headless", "claws",
    "minced", "frozen", "fresh", "live", "smoked",
]


def _pattern(word: str):
    return re.compile(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])")


_PATTERNS = {w: _pattern(w) for w in _SORTED}


def find_forms(text: str):
    """Form values named in the text, plus the text with those words blanked
    out. 'peeled and deveined' is matched as one phrase before 'peeled'."""
    t = (text or "").lower()
    values: List[str] = []
    rest = t
    for w in _SORTED:
        m = _PATTERNS[w].search(rest)
        if m:
            for v in _ALIASES[w]:
                if v not in values:
                    values.append(v)
            rest = rest[:m.start()] + " " * (m.end() - m.start()) + rest[m.end():]
    return values, rest


def label(value) -> str:
    v = getattr(value, "value", value)
    return LABELS.get(v, str(v or "").replace("_", " ").title())


def order_word(value) -> str:
    v = getattr(value, "value", value)
    return ORDER_WORD.get(v, str(v or ""))
