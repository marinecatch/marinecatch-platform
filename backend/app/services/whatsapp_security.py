"""
Webhook safety for the WhatsApp channel (pure functions, no database).

Meta signs every webhook call with the app secret: the header
X-Hub-Signature-256 holds "sha256=" plus the HMAC-SHA256 of the raw
request body. Checking it proves the call came from Meta.
"""
import hashlib
import hmac


def verify_signature(raw_body: bytes, header_value, app_secret: str) -> bool:
    """True when the header matches the body signed with the app secret."""
    if not app_secret or not header_value:
        return False
    if not header_value.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode("utf-8"), raw_body,
                        hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header_value[len("sha256="):])


def extract_referral(msg: dict) -> dict:
    """
    Advert details Meta attaches to the first message of a chat that started
    from a click-to-WhatsApp advert. Empty dict when the chat did not come
    from an advert.
    """
    ref = (msg or {}).get("referral")
    if not isinstance(ref, dict):
        return {}
    return {
        "ad_source_id":   ref.get("source_id"),
        "ad_source_type": ref.get("source_type"),   # "ad" or "post"
        "ad_source_url":  ref.get("source_url"),
        "ad_headline":    ref.get("headline"),
        "ctwa_clid":      ref.get("ctwa_clid"),
    }
