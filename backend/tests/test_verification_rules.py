import unittest

from app.services.verification_rules import (
    wholesale_checklist, is_eligible, missing_items, org_code_prefix,
    ELIGIBLE_ORG_TYPES,
)

FULL = {"name": "Jumba Ruins Monsoons Restaurant", "address": "Mtwapa Creek Rd",
        "city": "Mtwapa", "county": "Kilifi",
        "phone": "0700000000", "email": "kitchen@example.com"}
ALL_EVIDENCE = ["kra_pin", "premises_photo", "admin_call"]


class Checklist(unittest.TestCase):
    def test_complete_restaurant_is_eligible(self):
        rows = wholesale_checklist("restaurant", FULL, ALL_EVIDENCE)
        self.assertTrue(is_eligible(rows))
        self.assertEqual(missing_items(rows), [])

    def test_no_evidence_lists_three_gaps(self):
        rows = wholesale_checklist("restaurant", FULL, [])
        self.assertEqual(missing_items(rows),
                         ["Registration proof", "Trust signal", "Admin phone call"])

    def test_any_registration_proof_counts(self):
        for ev in ("kra_pin", "business_permit", "company_registration"):
            rows = wholesale_checklist("hotel", FULL,
                                       [ev, "business_till_payment", "admin_call"])
            self.assertTrue(is_eligible(rows), ev)

    def test_trade_reference_alone_is_not_enough(self):
        rows = wholesale_checklist("hotel", FULL, ["trade_reference", "admin_call"])
        self.assertIn("Registration proof", missing_items(rows))
        self.assertIn("Trust signal", missing_items(rows))

    def test_the_admin_call_is_required(self):
        rows = wholesale_checklist("hotel", FULL, ["kra_pin", "premises_photo"])
        self.assertEqual(missing_items(rows), ["Admin phone call"])

    def test_fisher_coop_is_not_eligible(self):
        rows = wholesale_checklist("fisher_coop", FULL, ALL_EVIDENCE)
        self.assertEqual(missing_items(rows), ["Eligible business type"])

    def test_resellers_are_eligible_types(self):
        for t in ("wholesaler", "retailer"):
            self.assertIn(t, ELIGIBLE_ORG_TYPES)

    def test_missing_phone_or_email_fails_contact(self):
        for key in ("phone", "email"):
            profile = dict(FULL, **{key: " "})
            rows = wholesale_checklist("hotel", profile, ALL_EVIDENCE)
            self.assertEqual(missing_items(rows), ["Contact phone and email"])

    def test_location_needs_city_and_address_or_county(self):
        no_city = dict(FULL, city="")
        no_street = dict(FULL, address="")
        no_both = dict(FULL, address="", county="")
        self.assertIn("Location", missing_items(
            wholesale_checklist("hotel", no_city, ALL_EVIDENCE)))
        self.assertNotIn("Location", missing_items(
            wholesale_checklist("hotel", no_street, ALL_EVIDENCE)))
        self.assertIn("Location", missing_items(
            wholesale_checklist("hotel", no_both, ALL_EVIDENCE)))

    def test_enum_values_are_accepted(self):
        class T:
            value = "restaurant"
        rows = wholesale_checklist(T(), FULL, ALL_EVIDENCE)
        self.assertTrue(is_eligible(rows))


class OrgCode(unittest.TestCase):
    def test_prefix(self):
        self.assertEqual(org_code_prefix("Kumbatia Seafood"), "KUMBATIA")
        self.assertEqual(org_code_prefix("Jumba Ruins Monsoons"), "JUMBA")
        self.assertEqual(org_code_prefix("  "), "ORG")
        self.assertEqual(org_code_prefix("Supercalifragilistic Ltd"), "SUPERCALIF")


if __name__ == "__main__":
    unittest.main()