import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, ".")
from app.services import staff_alert as sa


def utc(h, m=0):
    return datetime(2026, 12, 28, h, m, tzinfo=timezone.utc)


class Hours(unittest.TestCase):
    def test_nairobi_day_window(self):
        # Nairobi is UTC+3: 06:00 = 03:00 UTC, 20:00 = 17:00 UTC
        self.assertFalse(sa.should_alert(utc(2, 59)))   # 05:59
        self.assertTrue(sa.should_alert(utc(3, 0)))     # 06:00
        self.assertTrue(sa.should_alert(utc(16, 59)))   # 19:59
        self.assertFalse(sa.should_alert(utc(17, 0)))   # 20:00
        self.assertFalse(sa.should_alert(utc(22, 0)))   # 01:00 next day


class Params(unittest.TestCase):
    def test_no_newlines_or_long_runs(self):
        p = sa.alert_params("sourcing", "octopus,\n 20kg,    Karen", "254700000000")
        self.assertEqual(p[0], "Fish request: octopus, 20kg, Karen")
        self.assertNotIn("\n", p[0])
        self.assertEqual(p[1], "254700000000")

    def test_empty_summary_and_unknown_kind(self):
        self.assertEqual(sa.alert_params("human_request", "", "254700000000")[0],
                         "Asked for a person")
        self.assertEqual(sa.alert_params("weird", "x", "1")[0], "Request: x")

    def test_long_text_is_cut(self):
        self.assertLessEqual(len(sa.alert_params("sourcing", "x" * 500, "1")[0]), 120)


class Phones(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(sa.parse_phones("+254 707 939 810, 0712345678 ,abc,"),
                         ["254707939810", "254712345678"])
        self.assertEqual(sa.parse_phones(""), [])


if __name__ == "__main__":
    unittest.main()
