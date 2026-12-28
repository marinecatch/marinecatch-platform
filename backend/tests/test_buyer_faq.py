import sys
import unittest

sys.path.insert(0, ".")
from app.services import buyer_faq as f


class Intent(unittest.TestCase):
    def test_handbook_questions(self):
        cases = {
            "Where are you based?": "location",
            "Do you deliver to Nairobi?": "delivery",
            "How much is delivery to Kiambu?": "delivery",
            "Can I pay a deposit?": "payment",
            "What is the difference between wholesale and retail prices?": "wholesale",
            "How do you verify the seafood?": "trust",
            "Do you supply hotels and restaurants?": "b2b",
            "Can I visit your facility?": "visit",
            "Can you supply me every week?": "b2b",
            "I want to speak to a human": "human",
            "How long does it take?": "lead_time",
        }
        for text, want in cases.items():
            self.assertEqual(f.faq_intent(text), want, text)

    def test_plain_chat_has_no_intent(self):
        self.assertIsNone(f.faq_intent("tuna"))
        self.assertIsNone(f.faq_intent("hello there"))


class Delivery(unittest.TestCase):
    def test_known_town_quoted(self):
        t = f.faq_answer("delivery", "do you deliver to eldoret")
        self.assertIn("Eldoret: KES 1,200", t)
        self.assertNotIn("Kisumu", t)

    def test_nairobi_area_never_quotes_a_guess(self):
        t = f.faq_answer("delivery", "delivery to karen?")
        self.assertIn("KES 350 within 10 km", t)
        self.assertIn("team will confirm", t)

    def test_unknown_town_escalates(self):
        t = f.faq_answer("delivery", "delivery to kiambu?")
        self.assertIn("do not have a standard charge for Kiambu", t)
        self.assertIn("Eldoret", t)

    def test_no_town_lists_all(self):
        t = f.faq_answer("delivery", "how much is delivery")
        for s in ("KES 350", "Mombasa", "Machakos", "Nanyuki", "Eldoret", "Kisumu"):
            self.assertIn(s, t)


class Analyze(unittest.TestCase):
    def test_full_request(self):
        a = f.analyze("Can I get 20kg of red snapper fillets in Karen by friday?")
        self.assertEqual(a.species_key, "snapper")
        self.assertEqual(a.species_text, "red snapper")
        self.assertEqual(a.quantity_kg, 20)
        self.assertEqual(a.town, "karen")
        self.assertEqual(a.needed_by, "friday")
        self.assertIn("fillets", a.forms)
        self.assertTrue(a.looks_like_request)

    def test_swahili(self):
        a = f.analyze("Ninataka pweza kilo 10 Mombasa kesho")
        self.assertEqual(a.species_key, "octopus")
        self.assertEqual(a.town, "mombasa")
        self.assertEqual(a.needed_by, "kesho")

    def test_kamba_is_flagged_not_guessed(self):
        self.assertEqual(f.analyze("kamba please").species_key, "kamba")

    def test_no_false_species_inside_words(self):
        self.assertIsNone(f.analyze("I need a jackpot").species_key)

    def test_followup_details_only(self):
        a = f.analyze("15 kg to Thika next week")
        self.assertIsNone(a.species_key)
        self.assertTrue(a.has_details())
        self.assertEqual(a.town, "thika")

    def test_customer_type(self):
        self.assertEqual(f.analyze("I run a restaurant, need squid").customer_type, "restaurant")

    def test_missing_list(self):
        a = f.analyze("do you have octopus")
        m = f.missing_details(a)
        self.assertEqual(m[0], "how many kg")
        self.assertIn("your town or area", m)
        self.assertEqual(f.missing_details(f.analyze("octopus 10kg fresh nairobi tomorrow")), [])


if __name__ == "__main__":
    unittest.main()
