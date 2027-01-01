import sys
import unittest

sys.path.insert(0, ".")
from app.services import whatsapp_menu as m


class Menu(unittest.TestCase):
    def test_menu_with_stock_lists_it_and_invites_requests(self):
        t = m.buyer_menu_body(["Mackerel"])
        self.assertIn("In stock now: Mackerel", t)
        self.assertIn("type what you need", t)

    def test_menu_with_nothing_listed_still_invites_requests(self):
        t = m.buyer_menu_body([])
        self.assertIn("Nothing is listed right now", t)
        self.assertIn("type what you need", t)

    def test_menu_body_fits_whatsapp_limit(self):
        self.assertLessEqual(len(m.buyer_menu_body([f"Species {i}" for i in range(40)])), 1024)

    def test_long_stock_list_is_trimmed(self):
        self.assertIn("and 4 more", m.buyer_menu_body([f"S{i}" for i in range(10)]))

    def test_empty_fish_list_is_not_a_dead_end(self):
        t = m.no_fish_text()
        self.assertNotIn("check again later", t.lower())
        self.assertIn("Type what you need", t)

    def test_fish_list_ends_with_an_invitation(self):
        self.assertIn("not listed", m.fish_invite(True))

    def test_support_has_all_numbers_and_emails(self):
        t = m.support_text()
        for n in ("0707939810", "0181238400", "0798169857", "sales@marinecatchafrica.com"):
            self.assertIn(n, t)
        self.assertIn("Calls only: 0181238400", t)

    def test_fisher_texts(self):
        self.assertIn("andika", m.fisher_menu_body("sw"))
        self.assertIn("Choose an option", m.fisher_menu_body())
        self.assertIn("0707939810", m.fisher_support_text())
        self.assertIn("0181238400", m.fisher_support_text())


if __name__ == "__main__":
    unittest.main()
