import asyncio
import sys
import unittest
from types import SimpleNamespace as NS

sys.path.insert(0, ".")
from app.services import buyer_chat, buyer_faq


class FakeSS:
    """Stands in for sourcing_service with an in-memory store."""
    def __init__(self, open_req=None):
        self.records = []
        self.open_req = open_req

    def record_request(self, db, phone, kind, a, raw, user=None):
        req = NS(kind=kind, species_key=a.species_key, species_text=a.species_text,
                 quantity_kg=a.quantity_kg, product_form=", ".join(a.forms) or None,
                 town=a.town, needed_by_text=a.needed_by, customer_type=a.customer_type)
        self.records.append(req)
        return req, True

    def open_recent_sourcing(self, db, phone):
        return self.open_req

    def add_followup(self, db, req, a, raw):
        req.quantity_kg = req.quantity_kg or a.quantity_kg
        req.town = req.town or a.town
        req.needed_by_text = req.needed_by_text or a.needed_by
        return req

    def missing_for(self, req):
        from app.services import sourcing_service as real
        return real.missing_for(req)

    def analysis_from(self, req):
        from app.services import sourcing_service as real
        return real.analysis_from(req)


async def _record(alerts, kind, summary, phone):
    alerts.append((kind, summary, phone))


def lot(kg=30, species="squid"):
    return NS(available_kg=kg, grade="A", condition="fresh", landing_site="kinondo",
              lot_number="LOT-1", species=species)


def run(text, lots=None, ss=None, user=None, alerts=None):
    sent = []

    async def send(phone, msg):
        sent.append(msg)

    ss = ss or FakeSS()
    handled = asyncio.run(buyer_chat.handle_free_text(
        None, "254700000000", text.lower(), user, send,
        lambda db, species=None, limit=50: (lots or {}).get(species, []),
        lambda db, u, l: "KES 900/kg", ss,
        notify=(None if alerts is None else
                (lambda kind, summary, phone: _record(alerts, kind, summary, phone)))))
    return handled, sent, ss


class Chat(unittest.TestCase):
    def test_unlisted_species_is_recorded_and_not_promised(self):
        handled, sent, ss = run("Do you have octopus?")
        self.assertTrue(handled)
        self.assertEqual(ss.records[0].species_key, "octopus")
        self.assertIn("not listed right now", sent[0])
        self.assertIn("can't confirm availability", sent[0])
        self.assertIn("how many kg", sent[0])
        self.assertNotIn("KES", sent[0])

    def test_listed_species_shows_real_stock(self):
        handled, sent, ss = run("Can I get 20kg of squid?", lots={"squid": [lot(30)]})
        self.assertTrue(handled)
        self.assertIn("30kg @ KES 900/kg", sent[0])
        self.assertIn("ORDER squid 20", sent[0])
        self.assertEqual(ss.records, [])

    def test_more_than_stock_records_the_shortfall(self):
        handled, sent, ss = run("I need 50kg squid", lots={"squid": [lot(30)]})
        self.assertIn("We have 30kg listed", sent[0])
        self.assertNotIn("ORDER squid", sent[0])
        self.assertEqual(len(ss.records), 1)

    def test_kamba_asks_which(self):
        handled, sent, ss = run("do you have kamba")
        self.assertIn("prawns or lobster", sent[0])

    def test_faq_location(self):
        handled, sent, ss = run("Where are you based?")
        self.assertTrue(handled)
        self.assertIn("Diani", sent[0])

    def test_delivery_known_town_not_recorded(self):
        handled, sent, ss = run("do you deliver to eldoret?")
        self.assertIn("KES 1,200", sent[0])
        self.assertEqual(ss.records, [])

    def test_delivery_unquoted_town_is_recorded_for_the_team(self):
        handled, sent, ss = run("How much is delivery to Kiambu?")
        self.assertEqual(ss.records[0].kind, "delivery_query")
        self.assertIn("do not have a standard charge", sent[0])

    def test_human(self):
        handled, sent, ss = run("I want to speak to a human")
        self.assertEqual(ss.records[0].kind, "human_request")
        self.assertIn("6am and 8pm", sent[0])

    def test_followup_attaches_details(self):
        req = NS(kind="sourcing", species_key="octopus", species_text="octopus",
                 quantity_kg=None, product_form=None, town=None,
                 needed_by_text=None, customer_type=None)
        handled, sent, ss = run("15 kg to Thika next week", ss=FakeSS(open_req=req))
        self.assertTrue(handled)
        self.assertEqual(req.quantity_kg, 15)
        self.assertEqual(req.town, "thika")
        self.assertIn("added that to your request", sent[0])

    def test_unrelated_text_is_not_handled(self):
        handled, sent, ss = run("thanks a lot")
        self.assertFalse(handled)
        self.assertEqual(sent, [])

    def test_detail_without_open_request_not_handled(self):
        handled, sent, ss = run("15 kg to Thika next week")
        self.assertFalse(handled)

    def test_no_price_or_time_invented_for_unlisted(self):
        _, sent, _ = run("can you source lobster next week")
        text = sent[0].lower()
        for bad in ("kes", "tomorrow", "days", "hours"):
            self.assertNotIn(bad, text)


class Alerts(unittest.TestCase):
    def test_new_request_alerts_staff_once(self):
        alerts = []
        run("Do you have octopus?", alerts=alerts)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0][0], "sourcing")
        self.assertIn("octopus", alerts[0][1])

    def test_update_to_existing_request_does_not_alert(self):
        class Repeat(FakeSS):
            def record_request(self, *a, **k):
                req, _ = super().record_request(*a, **k)
                return req, False
        alerts = []
        run("Do you have octopus?", ss=Repeat(), alerts=alerts)
        self.assertEqual(alerts, [])

    def test_human_and_delivery_query_alert(self):
        alerts = []
        run("I want to speak to a human", alerts=alerts)
        run("How much is delivery to Kiambu?", alerts=alerts)
        self.assertEqual([a[0] for a in alerts], ["human_request", "delivery_query"])

    def test_faq_and_stock_answers_do_not_alert(self):
        alerts = []
        run("Where are you based?", alerts=alerts)
        run("do you have squid", lots={"squid": [lot(30)]}, alerts=alerts)
        self.assertEqual(alerts, [])

    def test_alert_failure_never_blocks_the_reply(self):
        async def boom(kind, summary, phone):
            raise RuntimeError("down")
        sent = []

        async def send(phone, msg):
            sent.append(msg)
        import asyncio
        handled = asyncio.run(buyer_chat.handle_free_text(
            None, "254700000000", "do you have octopus", None, send,
            lambda db, species=None, limit=50: [], lambda *a: "", FakeSS(), notify=boom))
        self.assertTrue(handled)
        self.assertEqual(len(sent), 1)


if __name__ == "__main__":
    unittest.main()


class Forms(unittest.TestCase):
    def cubes(self):
        l = lot(species="tuna")
        l.product_form, l.processed_form = "whole_gutted", "cubes"
        return l

    def test_form_in_stock_shows_form_and_order_command(self):
        _, sent, ss = run("Do you have tuna cubes? 5kg", lots={"tuna": [self.cubes()]})
        self.assertIn("Cubes: 30kg", sent[0])
        self.assertIn("ORDER tuna cubes 5", sent[0])
        self.assertEqual(ss.records, [])

    def test_form_not_listed_is_recorded_and_other_forms_named(self):
        whole = lot(species="tuna")
        whole.product_form, whole.processed_form = "whole_gutted", None
        _, sent, ss = run("Do you have tuna slices? 5kg", lots={"tuna": [whole]})
        self.assertIn("Tuna (Slices) is not listed", sent[0])
        self.assertIn("Whole, gutted", sent[0])
        self.assertEqual(len(ss.records), 1)

    def test_no_form_named_lists_every_form(self):
        whole = lot(species="tuna")
        whole.product_form, whole.processed_form = "whole_gutted", None
        _, sent, _ = run("Do you have tuna? 5kg", lots={"tuna": [whole, self.cubes()]})
        self.assertIn("Cubes: 30kg", sent[0])
        self.assertIn("Whole, gutted: 30kg", sent[0])
