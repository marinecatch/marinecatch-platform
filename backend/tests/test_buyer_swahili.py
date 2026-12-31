import asyncio
import sys
import unittest
from types import SimpleNamespace as NS

sys.path.insert(0, ".")
from app.services import buyer_chat, buyer_faq, buyer_faq_sw, buyer_lang
from tests.test_buyer_chat import FakeSS, lot


class Detect(unittest.TestCase):
    def test_swahili(self):
        for t in ("Habari, nataka kujua bei ya pweza", "mnayo samaki leo?",
                  "Naomba kuongea na mtu", "bei gani ya jodari", "asante sana",
                  "Nataka tuna 20kg Thika kesho"):
            self.assertEqual(buyer_lang.detect(t), "sw", t)

    def test_english(self):
        for t in ("Do you have squid?", "How much is tuna per kg", "please call me",
                  "I need 20 kg of prawns delivered to Karen tomorrow"):
            self.assertEqual(buyer_lang.detect(t), "en", t)

    def test_no_signal(self):
        for t in ("20kg", "Thika", "ok", "", None):
            self.assertIsNone(buyer_lang.detect(t), t)

    def test_neutral_message_follows_conversation(self):
        self.assertEqual(buyer_lang.resolve("20kg Thika", ["nataka jodari", "habari"]), "sw")
        self.assertEqual(buyer_lang.resolve("20kg Thika", ["do you have tuna"]), "en")
        self.assertEqual(buyer_lang.resolve("20kg Thika", []), "en")

    def test_current_message_wins_over_history(self):
        self.assertEqual(buyer_lang.resolve("do you deliver to Thika", ["nataka jodari"]), "en")
        self.assertEqual(buyer_lang.resolve("nataka jodari", ["do you have tuna"]), "sw")


def run(text, lang="sw", lots=None, ss=None):
    sent, ss = [], ss or FakeSS()

    async def send(phone, msg):
        sent.append(msg)

    def get_lots(db, species=None, limit=50):
        return lots or []

    async def go():
        return await buyer_chat.handle_free_text(
            None, "254700000000", text, None, send, get_lots,
            lambda db, user, l: "KES 1,000/kg", ss, lang=lang)
    return asyncio.run(go()), sent, ss


class SwahiliReplies(unittest.TestCase):
    def test_every_english_answer_has_a_swahili_one(self):
        for key in buyer_faq.FAQ_TEXT:
            if key in ("delivery_header", "delivery_general", "payment"):
                continue
            self.assertIn(key, buyer_faq_sw.FAQ_TEXT_SW, key)
        self.assertIn("delivery_header", buyer_faq_sw.FAQ_TEXT_SW)

    def test_payment_answer_in_swahili_has_the_numbers(self):
        _, sent, _ = run("naweza kulipa amana?")
        self.assertIn("KES 10,000", sent[0])
        self.assertIn("50%", sent[0])
        self.assertIn("M-Pesa", sent[0])

    def test_delivery_answer_in_swahili(self):
        _, sent, _ = run("mnaleta Mombasa?")
        self.assertIn("Mombasa: KES 300 hadi 700", sent[0])

    def test_english_unchanged(self):
        _, sent, _ = run("do you deliver to Mombasa", lang="en")
        self.assertIn("Mombasa: KES 300 to 700", sent[0])

    def test_unlisted_species_request_in_swahili(self):
        handled, sent, ss = run("nataka dorado 20kg Thika")
        self.assertTrue(handled)
        self.assertEqual(len(ss.records), 1)                    # still saved for the team
        self.assertIn("haipo kwenye orodha", sent[0])
        self.assertIn("kuanzia 6am hadi 8pm", sent[0])
        self.assertIn("tarehe unayotaka", sent[0])              # asks for what is missing, in Kiswahili
        self.assertNotIn("Our team", sent[0])

    def test_listed_species_in_swahili_keeps_real_stock_and_command(self):
        handled, sent, ss = run("nataka squid 10kg", lots=[lot(30, "squid")])
        self.assertTrue(handled)
        self.assertIn("waliopo sasa", sent[0])
        self.assertIn("30kg", sent[0])
        self.assertIn("ORDER squid", sent[0])                   # commands stay English

    def test_human_request_in_swahili(self):
        _, sent, ss = run("nataka kuongea na mtu")
        self.assertIn("Asante", sent[0])
        self.assertEqual(ss.records[0].kind, "human_request")

    def test_no_swahili_reply_states_a_time_or_price_of_its_own(self):
        for key, text in buyer_faq_sw.FAQ_TEXT_SW.items():
            self.assertNotIn("siku moja", text, key)            # no "one day" promises


if __name__ == "__main__":
    unittest.main()
