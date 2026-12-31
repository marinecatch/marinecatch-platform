import asyncio
import sys
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace as NS

sys.path.insert(0, ".")
from app.services import staff_digest as sd


def utc(day, h, m=0):
    return datetime(2026, 12, day, h, m, tzinfo=timezone.utc)


def req(kind="sourcing", species="tuna", kg=15, town="thika", phone="254711111111"):
    return NS(kind=kind, species_text=species, species_key=species, quantity_kg=kg,
              town=town, phone_number=phone)


class FakeRepo:
    def __init__(self, reqs, claim=True):
        self.reqs, self.can_claim = reqs, claim
        self.finished = []

    def claim(self, day):
        return self.can_claim

    def requests(self, start, end):
        self.window = (start, end)
        return self.reqs

    def finish(self, day, ok, count, error=None):
        self.finished.append((ok, count, error))


def run(repo, now, phones="0707939810", force=False, result=None):
    sent = []

    async def send(phone, name, lang, params):
        sent.append((phone, name, params))
        return result if result is not None else {"messages": [{"id": "x"}]}

    n = asyncio.run(sd.run_if_due(repo, now, send, phones, "overnight_requests_digest", "en", force))
    return n, sent


class Timing(unittest.TestCase):
    def test_due_from_6am_to_11am_nairobi(self):
        self.assertFalse(sd.is_due(utc(30, 2, 59)))    # 05:59 EAT
        self.assertTrue(sd.is_due(utc(30, 3, 0)))      # 06:00 EAT
        self.assertTrue(sd.is_due(utc(30, 7, 59)))     # 10:59 EAT
        self.assertFalse(sd.is_due(utc(30, 8, 0)))     # 11:00 EAT

    def test_window_is_last_night_8pm_to_6am(self):
        start, end = sd.quiet_window(utc(30, 3, 30))   # 06:30 EAT on 30 Dec
        self.assertEqual(start, utc(29, 17, 0))        # 20:00 EAT on 29 Dec
        self.assertEqual(end, utc(30, 3, 0))           # 06:00 EAT on 30 Dec


class Params(unittest.TestCase):
    def test_count_and_one_line(self):
        p = sd.build_params([req(), req(kind="human_request", species=None, kg=None, town=None)])
        self.assertEqual(p[0], "2")
        self.assertNotIn("\n", p[1])
        self.assertIn("Fish request: tuna, 15kg, Thika (254711111111)", p[1])
        self.assertIn("Asked for a person", p[1])

    def test_long_list_is_cut_to_fit(self):
        many = [req(species="octopus tentacles", phone=f"2547000000{i:02d}") for i in range(60)]
        p = sd.build_params(many)
        self.assertLessEqual(len(p[1]), 1000)
        self.assertIn("more, see the Buyer Requests page", p[1])
        self.assertEqual(p[0], "60")


class Sending(unittest.TestCase):
    NOW = utc(30, 3, 30)

    def test_sends_once_to_each_phone_and_marks_sent(self):
        repo = FakeRepo([req()])
        n, sent = run(repo, self.NOW, phones="0707939810,0181238400")
        self.assertEqual(n, 2)
        self.assertEqual({s[0] for s in sent}, {"254707939810", "254181238400"})
        self.assertEqual(repo.finished, [(True, 1, "")])

    def test_nothing_overnight_sends_nothing(self):
        repo = FakeRepo([])
        self.assertEqual(run(repo, self.NOW)[0], 0)
        self.assertEqual(repo.finished, [(True, 0, None)])

    def test_not_due_sends_nothing_and_does_not_claim(self):
        repo = FakeRepo([req()])
        self.assertEqual(run(repo, utc(30, 12, 0))[0], 0)
        self.assertEqual(repo.finished, [])

    def test_already_claimed_by_other_worker(self):
        self.assertEqual(run(FakeRepo([req()], claim=False), self.NOW)[0], 0)

    def test_failed_send_is_recorded_for_retry(self):
        repo = FakeRepo([req()])
        n, _ = run(repo, self.NOW, result={"error": {"message": "template not found"}})
        self.assertEqual(n, 0)
        self.assertFalse(repo.finished[0][0])
        self.assertIn("template not found", repo.finished[0][2])

    def test_no_phones_does_nothing(self):
        self.assertEqual(run(FakeRepo([req()]), self.NOW, phones="")[0], 0)

    def test_force_ignores_the_clock_and_does_not_mark_the_day(self):
        repo = FakeRepo([req()])
        n, _ = run(repo, utc(30, 12, 0), force=True)
        self.assertEqual(n, 1)
        self.assertEqual(repo.finished, [])


if __name__ == "__main__":
    unittest.main()
