"""
Which language is a WhatsApp buyer writing in: English or Kiswahili?

Pure functions. A message with clear Kiswahili words gets a Kiswahili reply.
A message with no clear signal (like "20kg" or "Thika") follows the language of
the buyer's last few messages, so a conversation does not flip back to English.
Mixed Swahili-English ("Sheng") counts as Kiswahili when Swahili words lead.
"""
import re

_SW = {
    "nataka", "ninataka", "naomba", "ningependa", "habari", "mambo", "vipi",
    "asante", "shukrani", "tafadhali", "samahani", "karibu", "sawa", "poa",
    "mnayo", "mna", "unayo", "kuna", "hakuna", "bei", "gani", "kiasi",
    "samaki", "dagaa", "kamba", "pweza", "ngisi", "kaa", "jodari", "nguru",
    "changu", "wapi", "mko", "uko", "mnaleta", "mnasafirisha", "usafirishaji",
    "malipo", "lipa", "kulipa", "amana", "kesho", "leo", "wiki", "ijayo",
    "kilo", "nitapata", "nipate", "naweza", "tunaweza", "tunataka", "kwa",
    "ya", "wa", "na", "ni", "hii", "huu", "hizi", "yangu", "wetu", "mtu",
    "kuongea", "msaada", "nisaidie", "bado", "pia", "lakini", "sana",
    "mzigo", "oda", "agiza", "ninahitaji", "tunahitaji", "mnauza",
    "nairobi", "karibuni", "jambo", "salama",
}
# words that appear in both languages or are names; they carry no signal
_NEUTRAL = {"na", "ni", "kwa", "ya", "wa", "kilo", "kamba", "kaa", "nairobi", "bei",
            "oda", "mna", "sawa", "poa", "mambo", "hii"}
_STRONG = _SW - _NEUTRAL

_EN = {
    "the", "you", "your", "have", "do", "does", "how", "much", "many", "want",
    "need", "please", "hello", "hi", "hey", "price", "available", "deliver",
    "delivery", "thanks", "thank", "can", "could", "would", "when", "what",
    "where", "which", "order", "fish", "buy", "looking", "for", "is", "are",
    "i", "we", "my", "our", "with", "and", "to", "of", "in", "on", "tomorrow",
    "today", "week",
}

_WORD = re.compile(r"[a-zA-Z']+")


def _words(text):
    return [w.lower() for w in _WORD.findall(text or "")]


def _score(text):
    ws = _words(text)
    sw = sum(1 for w in ws if w in _STRONG)
    en = sum(1 for w in ws if w in _EN)
    return sw, en


def detect(text):
    """'sw', 'en', or None when the message gives no clear signal."""
    sw, en = _score(text)
    if sw and sw >= en:
        return "sw"
    if en and en > sw:
        return "en"
    if sw:
        return "sw"
    return None


def resolve(text, recent_texts=()):
    """
    Language for the reply. recent_texts: the buyer's previous messages, newest first.
    Falls back to the most recent message that shows a language, then English.
    """
    now = detect(text)
    if now:
        return now
    for t in list(recent_texts)[:3]:
        past = detect(t)
        if past:
            return past
    return "en"
