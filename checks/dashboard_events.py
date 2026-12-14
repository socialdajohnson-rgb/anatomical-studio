"""Independent AS-006 contract checks. No model, files or clock required."""
import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dashboard.activity import worker_event

JOB = "AS-901"
NOW = 1_800_000_000
RUN = dict(task=JOB, role="opus", start_epoch=NOW - 60, status="running")
PENDING = dict(RUN, status="pending-review")
RESULT = dict(task=JOB, status="review", elapsed=12.5, recorded=NOW - 20)


class WorkerEventTests(unittest.TestCase):
    def event(self, dispatch=None, receipt=None, *, role="opus", checked=False, alive=False):
        records = (dispatch or {}, receipt or {})
        before = copy.deepcopy(records)
        event = worker_event(JOB, role, *records, checked, alive, NOW)
        self.assertEqual(records, before)
        self.assertEqual(set(event), {"id", "agent", "state", "started", "ended",
                                      "duration", "checked"})
        self.assertEqual((event["id"], event["agent"]), (JOB, role))
        self.assertIs(type(event["checked"]), bool)
        self.assertNotIn("SECRET", json.dumps(event, allow_nan=False))
        return event

    def test_liveness_and_failure(self):
        for d, r, alive, state in [
            (RUN, None, True, "running"),
            (RUN, None, False, "interrupted"),
            (dict(RUN, status="interrupted-or-blocked"), None, False, "interrupted"),
            (None, dict(task=JOB, status="started"), True, "interrupted"),
            (None, dict(task=JOB, status="blocked"), False, "blocked"),
        ]:
            with self.subTest(state=state, alive=alive):
                self.assertEqual(self.event(d, r, alive=alive)["state"], state)
        self.assertNotEqual(self.event(checked=True)["state"], "done")

    def test_review_is_separate_from_completion_and_payload_stays_private(self):
        d = dict(PENDING, path="/SECRET", prompt="SECRET")
        r = dict(RESULT, answer="SECRET", extra={"details": "SECRET"})
        for checked, state in [(False, "review"), (True, "done")]:
            result = self.event(d, r, checked=checked)
            self.assertEqual(result["state"], state)
            self.assertIs(result["checked"], checked)
            self.assertEqual(result["ended"], NOW - 20)
            self.assertEqual(result["duration"], 12.5)

    def test_old_receipts_and_absent_timing(self):
        q = dict(task=JOB, status="review", elapsed_sec=3.5, recorded=NOW - 5)
        self.assertEqual(self.event(receipt=q, role="qwen")["started"], NOW - 8.5)
        o = dict(task=JOB, status="review", start=NOW - 20, elapsed=5)
        self.assertEqual(self.event(receipt=o)["ended"], NOW - 15)
        bare = self.event(receipt=dict(task=JOB, status="review"))
        for key in ("started", "ended", "duration"):
            self.assertIsNone(bare[key])
        self.assertIsNone(self.event(PENDING, dict(RESULT, elapsed=None))["duration"])

    def test_conflicting_or_incomplete_records(self):
        for d, r in [
            (dict(RUN, task="AS-902"), None),
            (dict(RUN, role="qwen"), None),
            (PENDING, dict(RESULT, task="AS-902")),
            (dict(RUN, status="SECRET"), None),
            (None, dict(task=JOB)),
            (None, dict(RESULT, status="SECRET")),
            (PENDING, None),
            (PENDING, dict(task=JOB, status="started")),
            (dict(RUN, start_epoch=NOW + 11), None),
        ]:
            with self.subTest(dispatch=d, receipt=r):
                self.assertEqual(self.event(d, r, alive=True, checked=True)["state"], "invalid")

    def test_unusable_timing_is_never_displayed(self):
        for value in [True, False, float("nan"), float("inf"), -1]:
            with self.subTest(value=value):
                receipt = dict(task=JOB, status="review", elapsed=value, recorded=value)
                result = self.event(receipt=receipt)
                for key in ("started", "ended", "duration"):
                    self.assertIsNone(result[key])


if __name__ == "__main__":
    unittest.main()
