"""Order-stage alerts reach buyers outside the 24-hour WhatsApp window."""
import asyncio
import pathlib
import unittest
from unittest import mock

from app.services import order_status_alerts as a

ROOT = pathlib.Path(__file__).resolve().parents[2]
OK = {"messages": [{"id": "wamid.1"}]}
WINDOW = {"error": {"code": 131047, "message": "Re-engagement message"}}
BAD_TOKEN = {"error": {"code": 190, "message": "token expired"}}


class Pure(unittest.TestCase):
    def test_every_stage_has_text_and_label(self):
        for st in a.LABELS:
            self.assertIn("#7", a.status_text(st, 7, 5, "tuna"))
            self.assertEqual(len(a.template_params(st, 7, 5, "tuna")), 3)

    def test_unknown_stage_has_no_text(self):
        self.assertIsNone(a.status_text("pending_payment", 7, 5, "tuna"))

    def test_params_have_no_newlines(self):
        p = a.template_params("preparing", 7, 5, "red\nsnapper")
        self.assertTrue(all("\n" not in x for x in p))

    def test_accepted(self):
        self.assertTrue(a.accepted(OK))
        self.assertFalse(a.accepted(WINDOW))
        self.assertFalse(a.accepted({}))
        self.assertFalse(a.accepted(None))

    def test_needs_template_only_for_window_errors(self):
        self.assertTrue(a.needs_template(WINDOW))
        self.assertFalse(a.needs_template(BAD_TOKEN))
        self.assertFalse(a.needs_template(OK))

    def test_describe_failure(self):
        self.assertIn("131047", a.describe_failure(WINDOW))


def run(coro):
    return asyncio.run(coro)


class Fallback(unittest.TestCase):
    def setUp(self):
        try:
            from app.services import whatsapp_service as ws
        except Exception as e:  # sandbox without httpx/settings deps
            self.skipTest(f"whatsapp_service not importable here: {e}")
        self.ws = ws

    def call(self, text_result, tmpl_result=None):
        ws = self.ws
        with mock.patch.object(ws, "send_text", mock.AsyncMock(return_value=text_result)), \
             mock.patch.object(ws, "send_template", mock.AsyncMock(return_value=tmpl_result)) as t:
            out = run(ws.send_with_fallback("0712345678", "hi", "order_status_update", "en", ["1", "2", "3"]))
            return out, t

    def test_text_accepted_no_template(self):
        out, t = self.call(OK)
        self.assertEqual(out["channel"], "text")
        t.assert_not_called()

    def test_window_closed_uses_template(self):
        out, t = self.call(WINDOW, OK)
        self.assertTrue(out["sent"])
        self.assertEqual(out["channel"], "template")
        t.assert_called_once()

    def test_template_also_refused_reports_failure(self):
        out, _ = self.call(WINDOW, {"error": {"code": 132001, "message": "template missing"}})
        self.assertFalse(out["sent"])
        self.assertIn("132001", out["detail"])

    def test_other_error_does_not_try_template(self):
        out, t = self.call(BAD_TOKEN)
        self.assertFalse(out["sent"])
        t.assert_not_called()

    def test_never_raises(self):
        ws = self.ws
        with mock.patch.object(ws, "send_text", mock.AsyncMock(side_effect=RuntimeError("boom"))):
            out = run(ws.send_with_fallback("0712345678", "hi", "t", "en", []))
        self.assertFalse(out["sent"])

    def test_normalize_phone(self):
        n = self.ws.normalize_phone
        self.assertEqual(n("0712 345 678"), "254712345678")
        self.assertEqual(n("+254712345678"), "254712345678")


class RouteGuards(unittest.TestCase):
    def test_status_route_uses_fallback_and_reports(self):
        src = (ROOT / "backend/app/api/v1/routes/orders.py").read_text()
        i = src.index("async def api_update_status")
        body = src[i:i + 7000]
        self.assertIn("send_with_fallback", body)
        self.assertIn('"notification": notification', body)
        self.assertNotIn("await send_text(", body)

    def test_admin_page_warns_when_not_notified(self):
        html = (ROOT / "frontend/admin/pages/orders.html").read_text()
        self.assertIn("NOT notified", html)


if __name__ == "__main__":
    unittest.main()
