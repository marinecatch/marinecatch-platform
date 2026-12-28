import sys
import unittest
from types import SimpleNamespace as NS

sys.path.insert(0, ".")
from app.services import sourcing_service as ss
from app.services.buyer_faq import analyze


def blank():
    return NS(species_key=None, species_text=None, quantity_kg=None,
              product_form=None, town=None, needed_by_text=None,
              customer_type=None, raw_text=None, notes=None)


class Apply(unittest.TestCase):
    def test_first_message_fills_fields_and_raw_text(self):
        r = blank()
        ss._apply(r, analyze("do you have 10kg fresh squid for my restaurant in nairobi"),
                  "do you have ...", first=True)
        self.assertEqual(r.species_key, "squid")
        self.assertEqual(float(r.quantity_kg), 10.0)
        self.assertEqual(r.town, "nairobi")
        self.assertEqual(r.customer_type, "restaurant")
        self.assertEqual(r.raw_text, "do you have ...")

    def test_followup_fills_gaps_but_never_overwrites(self):
        r = blank()
        ss._apply(r, analyze("squid 10kg nairobi"), "squid 10kg nairobi", first=True)
        ss._apply(r, analyze("actually 25 kg to thika friday"), "actually 25 kg to thika friday",
                  first=False)
        self.assertEqual(float(r.quantity_kg), 10.0)   # kept
        self.assertEqual(r.town, "nairobi")            # kept
        self.assertEqual(r.needed_by_text, "friday")   # gap filled
        self.assertIn("actually 25 kg", r.notes)       # nothing lost

    def test_missing_for(self):
        r = blank()
        ss._apply(r, analyze("octopus 5kg"), "octopus 5kg", first=True)
        self.assertEqual(ss.missing_for(r),
                         ["the form you want (whole, fillets, fresh or frozen)",
                          "your town or area", "the date you need it"])

    def test_clean_phone(self):
        self.assertEqual(ss.clean_phone("+254 700 000 000"), "254700000000")
        self.assertEqual(ss.clean_phone("0700000000"), "254700000000")


if __name__ == "__main__":
    unittest.main()
