import unittest

from app.services import whatsapp_menu as m
from app.services import buyer_lang


class MenuLanguages(unittest.TestCase):
    def test_button_titles_fit_whatsapp_limit(self):
        for table in (m.BUYER_BUTTONS, m.FISHER_BUTTONS):
            for lang in ("en", "sw"):
                for b in m.buttons(table, lang):
                    self.assertLessEqual(len(b["title"]), 20, b["title"])

    def test_same_button_ids_in_both_languages(self):
        for table in (m.BUYER_BUTTONS, m.FISHER_BUTTONS):
            self.assertEqual([i for i, _ in table["en"]], [i for i, _ in table["sw"]])

    def test_footers_fit(self):
        for lang in ("en", "sw"):
            self.assertLessEqual(len(m.BUYER_FOOTER[lang]), 60)
            self.assertLessEqual(len(m.FISHER_FOOTER[lang]), 60)
            self.assertLessEqual(len(m.fisher_header("Abdalla Masudi", lang)), 60)

    def test_bodies_fit(self):
        labels = [f"Species number {i}" for i in range(30)]
        for lang in ("en", "sw"):
            self.assertLessEqual(len(m.buyer_menu_body(labels, lang)), 1000)
            self.assertLessEqual(len(m.fisher_menu_body(lang)), 1024)

    def test_swahili_menu_is_swahili_and_english_is_not(self):
        self.assertIn("Karibu", m.buyer_menu_body(["Tuna"], "sw"))
        self.assertIn("Welcome", m.buyer_menu_body(["Tuna"], "en"))
        self.assertNotIn("Karibu", m.buyer_menu_body(["Tuna"], "en"))

    def test_default_is_english(self):
        self.assertEqual(m.buyer_menu_body(["Tuna"]), m.buyer_menu_body(["Tuna"], "en"))
        self.assertIn("Support", m.support_text())

    def test_unknown_language_falls_back_to_english(self):
        self.assertEqual(m.support_text("fr"), m.support_text("en"))

    def test_commands_stay_english_in_swahili(self):
        self.assertIn("*ORDER tuna 20*", m.fish_invite(True, "sw"))
        self.assertIn("CATCH", m.log_catch_text("sw"))
        self.assertIn("MENU", m.support_text("sw"))
        self.assertIn("MENU", m.fisher_fallback("Juma", "sw"))

    def test_all_phone_numbers_in_both_languages(self):
        for lang in ("en", "sw"):
            t = m.support_text(lang)
            for n in ("0707939810", "0181238400", "0798169857"):
                self.assertIn(n, t)
            ft = m.fisher_support_text(lang)
            for n in ("0707939810", "0181238400", "0798169857"):
                self.assertIn(n, ft)

    def test_payouts_text_both_languages(self):
        en = m.payouts_text("Juma", 1500, 200, "01 Jan 2027", "en")
        sw = m.payouts_text("Juma", 1500, 200, "01 Jan 2027", "sw")
        self.assertIn("Your Payouts", en)
        self.assertIn("Malipo Yako", sw)
        self.assertIn("KES 1,500", sw)

    def test_fisher_who_writes_either_language_gets_that_language(self):
        self.assertEqual(buyer_lang.resolve("habari", []), "sw")
        self.assertEqual(buyer_lang.resolve("hello", []), "en")
        # a bare greeting follows the fisher's recent language
        self.assertEqual(buyer_lang.resolve("menu", ["nataka kujua bei ya pweza"]), "sw")
        self.assertEqual(buyer_lang.resolve("menu", ["what is the price of octopus"]), "en")
        # no history, no signal: English
        self.assertEqual(buyer_lang.resolve("menu", []), "en")

    def test_fish_and_orders_text_both_languages(self):
        self.assertIn("Samaki Waliopo", m.fish_header("sw"))
        self.assertIn("Available Seafood", m.fish_header("en"))
        self.assertIn("Hali ya Oda", m.my_orders_text("sw"))
        self.assertIn("ORDER STATUS 1", m.my_orders_text("sw"))
        self.assertIn("Hakuna kilichoorodheshwa", m.no_fish_text("sw"))


if __name__ == "__main__":
    unittest.main()
