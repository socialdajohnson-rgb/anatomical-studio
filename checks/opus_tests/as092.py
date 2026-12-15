"""AS-092 rehearsal: subject31.assess_freeze output feeds subject20.decide, all in memory.
Assumptions: the PM injects subject20 and subject31 before tests run, and result keys follow AS-020/AS-031.
The response hash is the SHA-256 of the sorted-JSON event history and freeze result. A naive in-test ledger advances only on "ready".
Unproved: decide cannot see freeze versions, so freeze binding rests on the response hash alone.
Reason codes, stage names and the completed_runs shape are unspecified.
Holding a new candidate against a different accepted hash is an interpretation.
IO, persistence and concurrency are untested."""
import copy
import hashlib
import json
import unittest


def h(label):
    return hashlib.sha256(label.encode()).hexdigest()


TASK, MODEL = "AS-092", "synthetic-model"
PACKET, BASE, FILE = h("packet"), h("base")[:40], h("file")
SRC = {c: h("source-" + c) for c in "ABC"}
V1, V2 = h("freeze-v1"), h("freeze-v2")
KNOWN = [PACKET, BASE, FILE, V1, V2, *SRC.values()]


def expected():
    return {"task": TASK, "packet_sha256": PACKET, "base_sha": BASE, "model": MODEL}


def receipt(attempt, status, response=None, **over):
    returned = status == "returned"
    r = dict(expected(), attempt=attempt, status=status, alive=False,
             response_sha256=response if returned else None,
             file_sha256=response if returned else None,
             tests_passed=returned, manager_approved=returned)
    r.update(over)
    return r


def develop_and_freeze(version):
    return [{"kind": "develop", "case": "A"}, {"kind": "develop", "case": "B"},
            {"kind": "freeze", "version": version}]


def setup(version):
    sel = [{"kind": "select", "case": c, "source": SRC[c]} for c in "ABC"]
    return sel + develop_and_freeze(version)


def scores(version, cases="ABC"):
    return [{"kind": "score", "case": c, "repeat": r, "version": version, "source": SRC[c]}
            for c in cases for r in (1, 2)]


REVISE = [{"kind": "revise"}]


def runs(result):
    n = result["completed_runs"]
    return n if isinstance(n, int) and not isinstance(n, bool) else len(n)


class RecoveryFrozenVersionIntegration(unittest.TestCase):
    def setUp(self):
        self.ledger = {"score": 0, "applied": []}

    def apply(self, decision, sha):
        if decision["action"] == "ready":
            self.ledger["score"] += 1
            self.ledger["applied"].append(sha)

    def assert_no_leak(self, result, *extra):
        text = json.dumps(result, sort_keys=True)
        for d in KNOWN + list(extra):
            self.assertNotIn(d, text)

    def freeze(self, events):
        snap = copy.deepcopy(events)
        result = subject31.assess_freeze(events)
        self.assertEqual(events, snap)
        self.assertLessEqual({"ok", "reason", "completed_runs", "reserved_exposed"}, set(result))
        self.assert_no_leak(result)
        return result

    def frozen_response(self, events):
        result = self.freeze(events)
        self.assertIs(result["ok"], True)
        self.assertEqual(runs(result), 6)
        return h(json.dumps([events, result], sort_keys=True))

    def decide(self, receipts, accepted=None):
        exp = expected()
        snap = copy.deepcopy((exp, receipts, accepted))
        out = subject20.decide(exp, receipts, accepted)
        self.assertEqual((exp, receipts, accepted), snap)
        self.assertLessEqual({"action", "reason"}, set(out))
        self.assertIsInstance(out["reason"], str)
        self.assert_no_leak(out, *[r.get("response_sha256") or "" for r in receipts if r.get("response_sha256")])
        return out

    def test_ready_applies_once_then_done_cannot_advance(self):
        sha = self.frozen_response(setup(V1) + scores(V1))
        recs = [receipt(1, "failed"), receipt(2, "returned", sha)]
        first = self.decide(recs)
        self.assertEqual(first["action"], "ready")
        self.apply(first, sha)
        self.assertEqual(self.ledger, {"score": 1, "applied": [sha]})
        for _ in range(2):
            again = self.decide(recs, accepted=sha)
            self.assertEqual(again["action"], "done")
            self.apply(again, sha)
        self.assertEqual(self.ledger, {"score": 1, "applied": [sha]})

    def test_changed_freeze_and_repeats_fail_closed(self):
        cases = {
            "stale_version": setup(V1) + scores(V2),
            "reused_freeze_after_revise": setup(V1) + scores(V1, "AB") + REVISE + develop_and_freeze(V1),
            "duplicate_repeat": setup(V1) + scores(V1) + scores(V1, "A")[:1],
            "premature_freeze": setup(V1)[:4] + [{"kind": "freeze", "version": V1}] + scores(V1),
            "wrong_source": setup(V1) + [dict(scores(V1, "A")[0], source=SRC["B"])],
        }
        for name, events in cases.items():
            with self.subTest(name):
                result = self.freeze(events)
                self.assertIs(result["ok"], False)
                self.assertLess(runs(result), 6)

    def test_revision_before_and_after_c(self):
        before = self.freeze(setup(V1) + scores(V1, "AB") + REVISE + develop_and_freeze(V2) + scores(V2))
        self.assertIs(before["ok"], True)
        self.assertEqual(runs(before), 6)
        self.assertFalse(before["reserved_exposed"])
        base = setup(V1) + scores(V1) + REVISE + develop_and_freeze(V2) + scores(V2, "AB")
        after = self.freeze(base)
        self.assertTrue(after["reserved_exposed"])
        refused = self.freeze(base + scores(V2, "C"))
        self.assertIs(refused["ok"], False)
        self.assertTrue(refused["reserved_exposed"])

    def test_changed_freeze_candidate_cannot_ride_prior_acceptance(self):
        old = self.frozen_response(setup(V1) + scores(V1))
        new = self.frozen_response(setup(V1) + scores(V1, "AB") + REVISE + develop_and_freeze(V2) + scores(V2))
        self.assertNotEqual(old, new)
        out = self.decide([receipt(1, "returned", new)], accepted=old)
        self.assertNotIn(out["action"], ("ready", "done"))
        self.apply(out, new)
        self.assertEqual(self.ledger["score"], 0)

    def test_missing_or_corrupt_file_hash_holds_even_if_accepted(self):
        sha = self.frozen_response(setup(V1) + scores(V1))
        for label, bad in (("missing", None), ("empty", ""), ("upper", FILE.upper())):
            for accepted in (None, sha):
                with self.subTest(label, accepted=bool(accepted)):
                    recs = [receipt(1, "failed"), receipt(2, "returned", sha, file_sha256=bad)]
                    out = self.decide(recs, accepted)
                    self.assertEqual(out["action"], "hold")
                    self.apply(out, sha)
        self.assertEqual(self.ledger["score"], 0)

    def test_unsafe_evidence_holds_and_unreviewed_needs_review(self):
        sha = self.frozen_response(setup(V1) + scores(V1))
        ok = receipt(2, "returned", sha)
        holds = {
            "active_attempt": [receipt(1, "running", alive=True), ok],
            "duplicate_ids": [receipt(2, "failed"), ok],
            "three_attempts": [receipt(1, "failed"), ok, receipt(3, "failed")],
            "string_boolean": [receipt(1, "returned", sha, tests_passed="true")],
            "provenance_mismatch": [receipt(1, "returned", sha, model="other-model")],
            "two_candidates": [receipt(1, "returned", h("other")), ok],
        }
        for name, recs in holds.items():
            with self.subTest(name):
                self.assertEqual(self.decide(recs)["action"], "hold")
        for field in ("tests_passed", "manager_approved"):
            with self.subTest(review=field):
                out = self.decide([receipt(1, "returned", sha, **{field: False})])
                self.assertEqual(out["action"], "review")
                self.apply(out, sha)
        self.assertEqual(self.ledger["score"], 0)
