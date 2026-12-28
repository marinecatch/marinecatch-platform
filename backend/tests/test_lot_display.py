import sys
import unittest
from types import SimpleNamespace as NS

sys.path.insert(0, ".")
from app.services import lot_display as d


def lot(status="available", vis="public", avail=10, reserved=0, active=True):
    return NS(lot_status=status, visibility=vis, available_kg=avail,
              reserved_kg=reserved, is_active=active)


class Display(unittest.TestCase):
    def test_withdrawn_lot_is_not_listed_and_not_called_available(self):
        l = lot(vis="private")
        self.assertFalse(d.is_listed(l))
        self.assertEqual(d.display_status(l), "withdrawn")
        self.assertFalse(d.is_finished(l))          # stays in the list, can be relisted

    def test_normal_lot_is_listed(self):
        l = lot()
        self.assertTrue(d.is_listed(l))
        self.assertEqual(d.display_status(l), "available")

    def test_sold_lots_are_finished(self):
        for s in ("sold", "delivered", "completed", "spoiled", "expired", "rejected"):
            self.assertTrue(d.is_finished(lot(status=s)), s)
            self.assertFalse(d.is_listed(lot(status=s)), s)
            self.assertEqual(d.display_status(lot(status=s)), s)

    def test_empty_stock_marked_available_is_treated_as_sold(self):
        l = lot(avail=0)
        self.assertTrue(d.is_finished(l))
        self.assertFalse(d.is_listed(l))
        self.assertEqual(d.display_status(l), "sold")

    def test_reserved_lot_with_no_free_stock_is_not_finished_or_listed(self):
        l = lot(status="reserved", avail=0, reserved=5)
        self.assertFalse(d.is_finished(l))
        self.assertFalse(d.is_listed(l))

    def test_partially_sold_is_listed(self):
        self.assertTrue(d.is_listed(lot(status="partially_sold", avail=4)))

    def test_inactive_lot_not_listed(self):
        self.assertFalse(d.is_listed(lot(active=False)))
        self.assertEqual(d.display_status(lot(active=False)), "inactive")

    def test_enum_style_status(self):
        e = NS(value="sold")
        self.assertTrue(d.is_finished(lot(status=e)))


if __name__ == "__main__":
    unittest.main()
