"""AS-104 restart-evidence gate (final correction of AS-020).

decide(expected, receipts, accepted) is a pure function that inspects
synthetic in-memory evidence for one task and returns a new dict containing
only "action" and a fixed "reason" string. It never recommends a retry,
performs IO, executes anything, mutates its inputs or echoes raw fields.

Inputs
  expected  dict with exactly task (AS-NNN), packet_sha256 (64 lowercase hex),
            base_sha (exactly 40 lowercase hex Git SHA) and model (non-empty str).
  receipts  list of attempt dicts carrying the four provenance fields, attempt
            (positive int, not bool), status (running/returned/failed) and
            alive (bool). Returned attempts also need response_sha256 and
            file_sha256 (64 lowercase hex) and strict-bool tests_passed and
            manager_approved. file_sha256 is the digest of the archived raw
            response, so it must equal response_sha256.
  accepted  None or the 64-hex response SHA256 already accepted for the task.

Decision precedence (first match wins; every early exit is "hold")
  1. corrupt_expected / corrupt_accepted / corrupt_receipts: malformed inputs.
  2. missing_evidence: empty receipt list.
  3. corrupt_receipt: any record malformed, including returned-record hashes
     or non-bool flags.
  4. provenance_mismatch: any record differs from expected.
  5. duplicate_attempt, attempt_limit_exceeded, attempt_sequence_gap:
     attempt numbers must be a contiguous prefix of [1, 2] in any order, so
     a lone attempt 2 or a gap holds.
  6. active_attempt: any running record.
  7. live_terminal_evidence: any returned/failed record still alive.
  8. digest_mismatch: returned file_sha256 differs from response_sha256.
  9. multiple_candidates: more than one returned attempt.
 10. accepted_without_candidate / no_returned_candidate: no returned attempt.
 11. With accepted set: accepted_mismatch if it is not the candidate's hash,
     accepted_unverified if the candidate lacks tests or PM approval,
     otherwise "done"/already_accepted_verified.
 12. Without accepted: "ready"/verified_result when tests passed and the
     manager approved; otherwise "review" with awaiting_tests or
     awaiting_manager_review.
"""

import copy
import re
import unittest

_TASK = re.compile(r"AS-[0-9]{3}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_GIT = re.compile(r"[0-9a-f]{40}")
_PROVENANCE = ("task", "packet_sha256", "base_sha", "model")
_STATUSES = frozenset({"running", "returned", "failed"})


def _result(action, reason):
    return {"action": action, "reason": reason}


def _hold(reason):
    return _result("hold", reason)


def _match(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _valid_expected(e):
    return (isinstance(e, dict) and set(e) == set(_PROVENANCE)
            and _match(_TASK, e["task"])
            and _match(_SHA256, e["packet_sha256"])
            and _match(_GIT, e["base_sha"])
            and isinstance(e["model"], str) and e["model"].strip() != "")


def _valid_receipt(r):
    if not isinstance(r, dict):
        return False
    if any(k not in r for k in _PROVENANCE + ("attempt", "status", "alive")):
        return False
    if type(r["attempt"]) is not int or r["attempt"] < 1:
        return False
    if not isinstance(r["status"], str) or r["status"] not in _STATUSES:
        return False
    if type(r["alive"]) is not bool:
        return False
    if r["status"] == "returned":
        return (_match(_SHA256, r.get("response_sha256"))
                and _match(_SHA256, r.get("file_sha256"))
                and type(r.get("tests_passed")) is bool
                and type(r.get("manager_approved")) is bool)
    return True


def decide(expected, receipts, accepted):
    if not _valid_expected(expected):
        return _hold("corrupt_expected")
    if accepted is not None and not _match(_SHA256, accepted):
        return _hold("corrupt_accepted")
    if not isinstance(receipts, list):
        return _hold("corrupt_receipts")
    if not receipts:
        return _hold("missing_evidence")
    if not all(_valid_receipt(r) for r in receipts):
        return _hold("corrupt_receipt")
    for r in receipts:
        for k in _PROVENANCE:
            if type(r[k]) is not str or r[k] != expected[k]:
                return _hold("provenance_mismatch")
    attempts = [r["attempt"] for r in receipts]
    if len(set(attempts)) != len(attempts):
        return _hold("duplicate_attempt")
    if len(attempts) > 2:
        return _hold("attempt_limit_exceeded")
    if sorted(attempts) != list(range(1, len(attempts) + 1)):
        return _hold("attempt_sequence_gap")
    if any(r["status"] == "running" for r in receipts):
        return _hold("active_attempt")
    if any(r["alive"] for r in receipts):
        return _hold("live_terminal_evidence")
    returned = [r for r in receipts if r["status"] == "returned"]
    if any(r["file_sha256"] != r["response_sha256"] for r in returned):
        return _hold("digest_mismatch")
    if len(returned) > 1:
        return _hold("multiple_candidates")
    if not returned:
        if accepted is not None:
            return _hold("accepted_without_candidate")
        return _hold("no_returned_candidate")
    c = returned[0]
    verified = c["tests_passed"] is True and c["manager_approved"] is True
    if accepted is not None:
        if accepted != c["response_sha256"]:
            return _hold("accepted_mismatch")
        if not verified:
            return _hold("accepted_unverified")
        return _result("done", "already_accepted_verified")
    if verified:
        return _result("ready", "verified_result")
    if not c["tests_passed"]:
        return _result("review", "awaiting_tests")
    return _result("review", "awaiting_manager_review")


_RESP = "a" * 64
_OTHER = "b" * 64
_EXP = {"task": "AS-104", "packet_sha256": "c" * 64,
        "base_sha": "d" * 40, "model": "synthetic-model"}


def _rec(attempt=1, status="returned", alive=False, **extra):
    r = dict(_EXP, attempt=attempt, status=status, alive=alive)
    if status == "returned":
        r.update(response_sha256=_RESP, file_sha256=_RESP,
                 tests_passed=True, manager_approved=True)
    r.update(extra)
    return r


class DecideRegressionTests(unittest.TestCase):
    def check(self, receipts, accepted, action, reason, expected=None):
        out = decide(_EXP if expected is None else expected, receipts, accepted)
        self.assertEqual(out, {"action": action, "reason": reason})

    def test_ready_for_verified_single_attempt(self):
        self.check([_rec()], None, "ready", "verified_result")

    def test_ready_after_failed_first_attempt_any_order(self):
        self.check([_rec(2), _rec(1, "failed")], None, "ready", "verified_result")

    def test_review_awaiting_tests_and_manager(self):
        self.check([_rec(tests_passed=False)], None, "review", "awaiting_tests")
        self.check([_rec(manager_approved=False)], None,
                   "review", "awaiting_manager_review")

    def test_done_for_matching_verified_accepted(self):
        self.check([_rec()], _RESP, "done", "already_accepted_verified")

    def test_unapproved_or_untested_cannot_imply_done(self):
        self.check([_rec(manager_approved=False)], _RESP,
                   "hold", "accepted_unverified")
        self.check([_rec(tests_passed=False)], _RESP,
                   "hold", "accepted_unverified")

    def test_accepted_hash_without_verified_candidate(self):
        self.check([_rec()], _OTHER, "hold", "accepted_mismatch")
        self.check([_rec(1, "failed")], _RESP,
                   "hold", "accepted_without_candidate")

    def test_attempt_numbering(self):
        self.check([_rec(2)], None, "hold", "attempt_sequence_gap")
        self.check([_rec(1, "failed"), _rec(3)], None,
                   "hold", "attempt_sequence_gap")
        self.check([_rec(1, "failed"), _rec(1)], None,
                   "hold", "duplicate_attempt")
        self.check([_rec(1, "failed"), _rec(2, "failed"), _rec(3)], None,
                   "hold", "attempt_limit_exceeded")

    def test_active_and_live_terminal_evidence(self):
        self.check([_rec(1, "running", alive=True)], None, "hold", "active_attempt")
        self.check([_rec(1, "running")], None, "hold", "active_attempt")
        self.check([_rec(alive=True)], None, "hold", "live_terminal_evidence")
        self.check([_rec(1, "failed", alive=True), _rec(2)], None,
                   "hold", "live_terminal_evidence")

    def test_digest_and_candidate_rules(self):
        self.check([_rec(file_sha256=_OTHER)], None, "hold", "digest_mismatch")
        self.check([_rec(1), _rec(2)], None, "hold", "multiple_candidates")
        self.check([_rec(1, "failed")], None, "hold", "no_returned_candidate")

    def test_corrupt_and_missing_evidence(self):
        self.check([], None, "hold", "missing_evidence")
        self.check((_rec(),), None, "hold", "corrupt_receipts")
        self.check([_rec(tests_passed=1)], None, "hold", "corrupt_receipt")
        self.check([_rec(attempt=True)], None, "hold", "corrupt_receipt")
        self.check([_rec(response_sha256=_RESP.upper(),
                         file_sha256=_RESP.upper())], None,
                   "hold", "corrupt_receipt")
        self.check([_rec(status="unknown")], None, "hold", "corrupt_receipt")
        self.check([_rec()], "A" * 64, "hold", "corrupt_accepted")

    def test_expected_validation(self):
        for key, bad in (("base_sha", "D" * 40), ("base_sha", "d" * 64),
                         ("task", "AS-1040"), ("packet_sha256", "c" * 63),
                         ("model", " ")):
            self.check([_rec()], None, "hold", "corrupt_expected",
                       expected=dict(_EXP, **{key: bad}))

    def test_provenance_mismatch(self):
        self.check([_rec(model="other-model")], None,
                   "hold", "provenance_mismatch")
        self.check([_rec(base_sha="e" * 40)], None,
                   "hold", "provenance_mismatch")

    def test_inputs_not_mutated_and_no_raw_fields(self):
        receipts = [_rec(1, "failed"), _rec(2)]
        snapshot = copy.deepcopy(receipts)
        out = decide(_EXP, receipts, None)
        self.assertEqual(receipts, snapshot)
        self.assertEqual(set(out), {"action", "reason"})
        self.assertNotIn(_RESP, out.values())