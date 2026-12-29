"""Supplier payout rules. Pure Python: no database, no Safaricom."""
import sys
import unittest
from types import SimpleNamespace as NS

sys.path.insert(0, ".")
from app.services import payout_rules as r


class Err(Exception):
    def __init__(self, code=None):
        super().__init__("boom")
        if code is not None:
            self.response = NS(status_code=code)


class CanStart(unittest.TestCase):
    def test_first_payout_is_allowed(self):
        self.assertEqual(r.can_start([], "pending"), (True, None))

    def test_successful_payout_cannot_be_repeated(self):
        ok, why = r.can_start([r.SUCCESS], "paid")
        self.assertFalse(ok)
        self.assertIn("already been paid", why)
        self.assertFalse(r.can_start([r.FAILED, r.SUCCESS], "processing")[0])

    def test_confirmed_failure_can_be_retried(self):
        self.assertTrue(r.can_start([r.FAILED], "failed")[0])
        self.assertTrue(r.can_start([r.FAILED, r.FAILED], "failed")[0])

    def test_unknown_blocks_retry(self):
        ok, why = r.can_start([r.UNKNOWN], "processing")
        self.assertFalse(ok)
        self.assertIn("unknown", why)
        self.assertFalse(r.can_start([r.FAILED, r.UNKNOWN], "processing")[0])

    def test_in_progress_and_reconciliation_block(self):
        for s in (r.PENDING, r.SUBMITTED, r.RECON):
            self.assertFalse(r.can_start([s], "processing")[0], s)

    def test_old_unclear_state_without_attempts_blocks(self):
        self.assertFalse(r.can_start([], "processing")[0])
        self.assertFalse(r.can_start([], "failed")[0])


class SubmitErrors(unittest.TestCase):
    def test_timeout_becomes_unknown(self):
        self.assertEqual(r.classify_submit_error(Err()), r.UNKNOWN)
        self.assertEqual(r.classify_submit_error(TimeoutError()), r.UNKNOWN)

    def test_server_error_and_throttle_are_unknown(self):
        for code in (500, 502, 503, 408, 429):
            self.assertEqual(r.classify_submit_error(Err(code)), r.UNKNOWN, code)

    def test_clear_refusal_is_failed(self):
        for code in (400, 401, 403, 404):
            self.assertEqual(r.classify_submit_error(Err(code)), r.FAILED, code)


class Transitions(unittest.TestCase):
    def test_success_is_final(self):
        for s in r.STATES:
            self.assertFalse(r.can_move(r.SUCCESS, s))

    def test_unknown_resolves_either_way(self):
        self.assertTrue(r.can_move(r.UNKNOWN, r.SUCCESS))
        self.assertTrue(r.can_move(r.UNKNOWN, r.FAILED))
        self.assertFalse(r.can_move(r.UNKNOWN, r.SUBMITTED))

    def test_failed_can_only_be_flagged_never_silently_paid(self):
        self.assertFalse(r.can_move(r.FAILED, r.SUCCESS))
        self.assertTrue(r.can_move(r.FAILED, r.RECON))
        with self.assertRaises(r.IllegalMove):
            r.check_move(r.FAILED, r.SUCCESS)


class Results(unittest.TestCase):
    def d(self, status=r.SUBMITTED, code=0, receipt="RK12ABC34D", paid=1500, expected=1500, elsewhere=False):
        return r.decide_result(status, code, receipt, paid, expected, elsewhere)[0]

    def test_good_success(self):
        self.assertEqual(self.d(), r.APPLY_SUCCESS)
        self.assertEqual(self.d(status=r.UNKNOWN), r.APPLY_SUCCESS)    # late result resolves an unknown

    def test_duplicate_callback_does_nothing(self):
        self.assertEqual(self.d(status=r.SUCCESS), r.DUPLICATE)
        self.assertEqual(self.d(status=r.SUCCESS, code=1), r.DUPLICATE)
        self.assertEqual(self.d(status=r.FAILED, code=2001), r.DUPLICATE)

    def test_same_receipt_on_another_payout_is_flagged(self):
        self.assertEqual(self.d(elsewhere=True), r.NEEDS_RECON)

    def test_wrong_amount_is_flagged_not_paid(self):
        self.assertEqual(self.d(paid=1400), r.NEEDS_RECON)
        self.assertEqual(self.d(paid=None), r.NEEDS_RECON)

    def test_missing_receipt_is_flagged(self):
        self.assertEqual(self.d(receipt=None), r.NEEDS_RECON)

    def test_success_after_recorded_failure_is_flagged(self):
        self.assertEqual(self.d(status=r.FAILED), r.NEEDS_RECON)

    def test_failure_result(self):
        for s in (r.PENDING, r.SUBMITTED, r.UNKNOWN):
            self.assertEqual(self.d(status=s, code=2001, receipt=None, paid=None), r.APPLY_FAILURE)
        self.assertEqual(self.d(status=r.RECON, code=2001), r.IGNORE)


if __name__ == "__main__":
    unittest.main()
