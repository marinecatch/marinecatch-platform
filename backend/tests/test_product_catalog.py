import re
import sys
import unittest
from types import SimpleNamespace as NS

sys.path.insert(0, ".")
from app.services import product_catalog as cat
from app.services import product_forms as pf


def lot(form="whole_ungutted", processed=None, kg=10):
    return NS(product_form=form, processed_form=processed, available_kg=kg)


class Forms(unittest.TestCase):
    def test_requested_forms_are_understood(self):
        cases = {
            "tuna slices": ["slices"], "kingfish slices": ["slices"],
            "dorado slices": ["slices"], "tuna cubes": ["cubes"],
            "calamari rings": ["rings"], "calamari tentacles": ["tentacles"],
            "octopus tentacles": ["tentacles"], "lobster tails": ["tails"],
            "peeled, headless and deveined prawns": ["peeled_deveined"],
            "peeled and deveined tail on": ["peeled_deveined_tail_on"],
            "tuna steaks": ["steaks"], "snapper fillets": ["fillet", "fillet_skinless"],
        }
        for text, want in cases.items():
            self.assertEqual(pf.find_forms(text)[0], want, text)

    def test_whole_and_ungutted_are_not_confused(self):
        self.assertEqual(pf.find_forms("ungutted")[0], ["whole_ungutted"])
        self.assertEqual(pf.find_forms("gutted")[0], ["whole_gutted"])
        self.assertEqual(pf.find_forms("whole")[0], ["whole_ungutted", "whole_gutted"])

    def test_every_order_word_maps_back(self):
        for value, _, word, _ in pf.FORMS:
            if value == "other":
                continue
            self.assertIn(value, pf.find_forms(word)[0], value)

    def test_enum_and_migration_match_the_form_list(self):
        enum_src = open("app/models/inventory_lot.py").read()
        start = enum_src.index("class ProductForm")
        block = enum_src[start:enum_src.index("\nclass ", start + 5)]
        values = set(re.findall(r'=\s*"([a-z_]+)"', block))
        self.assertEqual(values, {v for v, *_ in pf.FORMS})
        mig = open("alembic/versions/c5d9f1a3b7e2_more_product_forms.py").read()
        new = set(re.findall(r'"([a-z_]+)"', mig[mig.index("NEW_FORMS"):mig.index("def upgrade")]))
        old = {"whole_ungutted", "whole_gutted", "headed_gutted", "fillet",
               "dried", "smoked", "live", "other"}
        self.assertEqual(values - old, new)


class Parse(unittest.TestCase):
    def test_plain_order_still_works(self):
        p = cat.parse_product(None, "tuna 20", with_qty=True)
        self.assertEqual((p.species, p.qty, p.forms), ("tuna", 20.0, []))

    def test_order_with_form_either_way_round(self):
        for text in ("tuna cubes 5", "5kg tuna cubes", "5 kg tuna cubes"):
            p = cat.parse_product(None, text, with_qty=True)
            self.assertEqual((p.species, p.qty, p.forms), ("tuna", 5.0, ["cubes"]), text)

    def test_swahili_and_alias_species(self):
        self.assertEqual(cat.parse_product(None, "calamari rings 3", True).species, "squid")
        self.assertEqual(cat.parse_product(None, "pweza tentacles 2", True).species, "octopus")

    def test_decimal_quantity(self):
        self.assertEqual(cat.parse_product(None, "prawns peeled 2.5", True).qty, 2.5)

    def test_plain_lookup_has_no_leftover(self):
        self.assertEqual(cat.parse_product(None, "tuna cubes").leftover, "")
        self.assertNotEqual(cat.parse_product(None, "order tuna").leftover, "")

    def test_unknown_species(self):
        self.assertIsNone(cat.parse_product(None, "unicorn 5", True).species)

    def test_new_species_works_once_a_lot_exists(self):
        class DB:
            pass
        orig = cat.stocked_species
        cat.stocked_species = lambda db: {"bonito", "sea_cucumber"}
        try:
            self.assertEqual(cat.parse_product(DB(), "bonito 4", True).species, "bonito")
            self.assertEqual(cat.parse_product(DB(), "sea cucumber 4", True).species, "sea_cucumber")
        finally:
            cat.stocked_species = orig


class Lots(unittest.TestCase):
    def test_processed_form_wins(self):
        self.assertEqual(cat.effective_form(lot("whole_ungutted", "cubes")), "cubes")
        self.assertEqual(cat.effective_form(lot("whole_gutted")), "whole_gutted")

    def test_filter_and_listing(self):
        lots = [lot("whole_gutted"), lot("whole_ungutted", "cubes"), lot("whole_ungutted", "cubes")]
        self.assertEqual(len(cat.lots_in_forms(lots, ["cubes"])), 2)
        self.assertEqual(len(cat.lots_in_forms(lots, [])), 3)
        self.assertEqual(cat.forms_available(lots), ["whole_gutted", "cubes"])
        self.assertEqual(cat.forms_text(lots), "Whole, gutted, Cubes")


if __name__ == "__main__":
    unittest.main()
