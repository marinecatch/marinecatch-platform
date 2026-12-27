import hashlib
import hmac
import sys
import unittest

sys.path.insert(0, ".")
from app.services.whatsapp_security import verify_signature, extract_referral


def sign(body, secret):
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


class Signature(unittest.TestCase):
    body = b'{"entry":[{"changes":[]}]}'

    def test_valid(self):
        self.assertTrue(verify_signature(self.body, sign(self.body, "s3cret"), "s3cret"))

    def test_wrong_secret(self):
        self.assertFalse(verify_signature(self.body, sign(self.body, "other"), "s3cret"))

    def test_tampered_body(self):
        self.assertFalse(verify_signature(self.body + b" ", sign(self.body, "s3cret"), "s3cret"))

    def test_missing_or_malformed_header(self):
        self.assertFalse(verify_signature(self.body, None, "s3cret"))
        self.assertFalse(verify_signature(self.body, "", "s3cret"))
        self.assertFalse(verify_signature(self.body, "md5=abc", "s3cret"))

    def test_no_secret_never_verifies(self):
        self.assertFalse(verify_signature(self.body, sign(self.body, ""), ""))


class Referral(unittest.TestCase):
    def test_ad_chat(self):
        r = extract_referral({"referral": {"source_id": "123", "source_type": "ad",
                                           "headline": "Fresh squid", "ctwa_clid": "abc",
                                           "source_url": "https://fb.me/x"}})
        self.assertEqual(r["ad_source_id"], "123")
        self.assertEqual(r["ad_headline"], "Fresh squid")
        self.assertEqual(r["ctwa_clid"], "abc")

    def test_plain_chat(self):
        self.assertEqual(extract_referral({"text": {"body": "hi"}}), {})
        self.assertEqual(extract_referral(None), {})


if __name__ == "__main__":
    unittest.main()
