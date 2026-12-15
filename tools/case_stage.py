"""AS-116 pilot stage authorization policy for a recreational scan-to-art pilot (M1 readiness).

Interface:
    authorize_stage(slot, phase, operation, freeze_digest, artifact_freeze) -> (decision, reason)

    decision is ALLOW or DENY. reason is one fixed code from REASONS. Inputs are treated as
    untrusted plain JSON values. No input is echoed and no exception escapes for any JSON value.

    slot            exactly "A", "B" or "C"
    phase           "intake" | "development" | "scoring" | "delivery"
    operation       "inventory" | "header" | "visual_coverage" | "calibrate" | "segment" |
                    "render" | "compare" | "reopen"
    freeze_digest   64 lowercase hex characters. Required only in scoring and delivery.
    artifact_freeze {"digest": <64 lowercase hex>, "verified": <bool>}, exact keys. Required only
                    in scoring and delivery. Its digest must equal freeze_digest. Delivery also
                    requires verified is True.

Policy table:
    intake       inventory, header, visual_coverage   slots A, B, C   no freeze
    development  calibrate, segment, render           slots A, B      no freeze
    scoring      segment, render, compare             slots A, B, C   matching freeze
    delivery     reopen                               slots A, B, C   matching verified freeze

Checks run in this order: phase, operation, slot form, operation-in-phase, slot-in-phase,
freeze digest, artifact form, digest match, verification. This is a pure decision table. It
performs no execution, unlocking, I/O or approval. Acceptance stays with the manager.
"""
import re
import unittest

ALLOW = "allow"
DENY = "deny"

R_OK = "OK"
R_UNKNOWN_PHASE = "DENY_UNKNOWN_PHASE"
R_UNKNOWN_OPERATION = "DENY_UNKNOWN_OPERATION"
R_MALFORMED_SLOT = "DENY_MALFORMED_SLOT"
R_OPERATION_NOT_PERMITTED = "DENY_OPERATION_NOT_PERMITTED"
R_SLOT_NOT_PERMITTED = "DENY_SLOT_NOT_PERMITTED"
R_INVALID_FREEZE = "DENY_INVALID_FREEZE"
R_MALFORMED_ARTIFACT = "DENY_MALFORMED_ARTIFACT"
R_DIGEST_MISMATCH = "DENY_DIGEST_MISMATCH"
R_NOT_VERIFIED = "DENY_NOT_VERIFIED"
REASONS = frozenset({
    R_OK, R_UNKNOWN_PHASE, R_UNKNOWN_OPERATION, R_MALFORMED_SLOT, R_OPERATION_NOT_PERMITTED,
    R_SLOT_NOT_PERMITTED, R_INVALID_FREEZE, R_MALFORMED_ARTIFACT, R_DIGEST_MISMATCH,
    R_NOT_VERIFIED,
})

SLOTS = ("A", "B", "C")
PHASES = ("intake", "development", "scoring", "delivery")
OPERATIONS = ("inventory", "header", "visual_coverage", "calibrate", "segment", "render",
              "compare", "reopen")

# phase -> (allowed operations, allowed slots, needs freeze, needs verified)
_POLICY = {
    "intake": (frozenset({"inventory", "header", "visual_coverage"}), frozenset("ABC"), False, False),
    "development": (frozenset({"calibrate", "segment", "render"}), frozenset("AB"), False, False),
    "scoring": (frozenset({"segment", "render", "compare"}), frozenset("ABC"), True, False),
    "delivery": (frozenset({"reopen"}), frozenset("ABC"), True, True),
}
_DIGEST_RE = re.compile(r"[0-9a-f]{64}")
_ARTIFACT_KEYS = frozenset({"digest", "verified"})


def _is_digest(value):
    return type(value) is str and len(value) == 64 and _DIGEST_RE.fullmatch(value) is not None


def _artifact_ok(value):
    return (type(value) is dict and frozenset(value.keys()) == _ARTIFACT_KEYS
            and _is_digest(value.get("digest")) and type(value.get("verified")) is bool)


def authorize_stage(slot, phase, operation, freeze_digest, artifact_freeze):
    """Return (decision, reason) using fixed codes only. Pure and deterministic."""
    if type(phase) is not str or phase not in _POLICY:
        return (DENY, R_UNKNOWN_PHASE)
    if type(operation) is not str or operation not in OPERATIONS:
        return (DENY, R_UNKNOWN_OPERATION)
    if type(slot) is not str or slot not in SLOTS:
        return (DENY, R_MALFORMED_SLOT)
    ops, slots, needs_freeze, needs_verified = _POLICY[phase]
    if operation not in ops:
        return (DENY, R_OPERATION_NOT_PERMITTED)
    if slot not in slots:
        return (DENY, R_SLOT_NOT_PERMITTED)
    if needs_freeze:
        if not _is_digest(freeze_digest):
            return (DENY, R_INVALID_FREEZE)
        if not _artifact_ok(artifact_freeze):
            return (DENY, R_MALFORMED_ARTIFACT)
        if artifact_freeze["digest"] != freeze_digest:
            return (DENY, R_DIGEST_MISMATCH)
        if needs_verified and artifact_freeze["verified"] is not True:
            return (DENY, R_NOT_VERIFIED)
    return (ALLOW, R_OK)


_D1 = "0" * 64
_D2 = "ab" * 32
_GOOD = {"digest": _D1, "verified": True}

_EXPECTED_ALLOWED = frozenset(
    [("intake", op, s) for op in ("inventory", "header", "visual_coverage") for s in "ABC"]
    + [("development", op, s) for op in ("calibrate", "segment", "render") for s in "AB"]
    + [("scoring", op, s) for op in ("segment", "render", "compare") for s in "ABC"]
    + [("delivery", "reopen", s) for s in "ABC"]
)


class AuthorizeStageTests(unittest.TestCase):
    def test_full_table(self):
        self.assertEqual(len(_EXPECTED_ALLOWED), 27)
        for phase in PHASES:
            for op in OPERATIONS:
                for slot in SLOTS:
                    with self.subTest(phase=phase, op=op, slot=slot):
                        got = authorize_stage(slot, phase, op, _D1, dict(_GOOD))
                        if (phase, op, slot) in _EXPECTED_ALLOWED:
                            self.assertEqual(got, (ALLOW, R_OK))
                        else:
                            self.assertEqual(got[0], DENY)
                            self.assertIn(got[1], (R_OPERATION_NOT_PERMITTED, R_SLOT_NOT_PERMITTED))

    def test_development_rejects_slot_c(self):
        for op in ("calibrate", "segment", "render"):
            self.assertEqual(authorize_stage("C", "development", op, None, None),
                             (DENY, R_SLOT_NOT_PERMITTED))

    def test_early_phases_ignore_freeze_inputs(self):
        self.assertEqual(authorize_stage("A", "intake", "header", None, None), (ALLOW, R_OK))
        self.assertEqual(authorize_stage("B", "development", "render", 5, [1]), (ALLOW, R_OK))

    def test_frozen_phases_reject_bad_freeze(self):
        cases = [
            (None, _GOOD, R_INVALID_FREEZE), ("", _GOOD, R_INVALID_FREEZE),
            (_D1.upper().replace("0", "A"), _GOOD, R_INVALID_FREEZE),
            ("0" * 63, _GOOD, R_INVALID_FREEZE), ("0" * 63 + "g", _GOOD, R_INVALID_FREEZE),
            ("0" * 64 + "\n", _GOOD, R_INVALID_FREEZE), (64, _GOOD, R_INVALID_FREEZE),
            (_D1, None, R_MALFORMED_ARTIFACT), (_D1, _D1, R_MALFORMED_ARTIFACT),
            (_D1, {"digest": _D1}, R_MALFORMED_ARTIFACT),
            (_D1, {"digest": _D1, "verified": 1}, R_MALFORMED_ARTIFACT),
            (_D1, {"digest": "x", "verified": True}, R_MALFORMED_ARTIFACT),
            (_D1, {"digest": _D1, "verified": True, "extra": 0}, R_MALFORMED_ARTIFACT),
            (_D1, {"digest": _D2, "verified": True}, R_DIGEST_MISMATCH),
            (_D2, _GOOD, R_DIGEST_MISMATCH),
        ]
        for phase, op in (("scoring", "compare"), ("delivery", "reopen")):
            for fd, art, reason in cases:
                with self.subTest(phase=phase, fd=fd, art=art):
                    self.assertEqual(authorize_stage("C", phase, op, fd, art), (DENY, reason))

    def test_delivery_requires_verified_scoring_does_not(self):
        unverified = {"digest": _D2, "verified": False}
        self.assertEqual(authorize_stage("A", "delivery", "reopen", _D2, unverified),
                         (DENY, R_NOT_VERIFIED))
        self.assertEqual(authorize_stage("C", "scoring", "segment", _D2, unverified),
                         (ALLOW, R_OK))

    def test_unknown_phase_and_operation(self):
        for bad in ("", "Intake", "review", None, 1, True, [], {}, ["intake"], 1.5):
            with self.subTest(bad=bad):
                self.assertEqual(authorize_stage("A", bad, "header", _D1, _GOOD),
                                 (DENY, R_UNKNOWN_PHASE))
                self.assertEqual(authorize_stage("A", "intake", bad, _D1, _GOOD),
                                 (DENY, R_UNKNOWN_OPERATION))

    def test_malformed_slot(self):
        for bad in ("", "a", "D", "AB", " A", "A ", None, 0, ["A"], {"A": 1}, False):
            with self.subTest(bad=bad):
                self.assertEqual(authorize_stage(bad, "intake", "inventory", None, None),
                                 (DENY, R_MALFORMED_SLOT))

    def test_check_precedence(self):
        self.assertEqual(authorize_stage("Z", "nope", "nope", None, None), (DENY, R_UNKNOWN_PHASE))
        self.assertEqual(authorize_stage("Z", "intake", "nope", None, None),
                         (DENY, R_UNKNOWN_OPERATION))
        self.assertEqual(authorize_stage("Z", "delivery", "compare", None, None),
                         (DENY, R_MALFORMED_SLOT))
        self.assertEqual(authorize_stage("C", "delivery", "compare", None, None),
                         (DENY, R_OPERATION_NOT_PERMITTED))

    def test_no_echo_fixed_codes_and_determinism(self):
        marker = "SYNTH-MARKER-7f3a"
        calls = [(marker, "intake", "header", marker, marker),
                 ("A", marker, "header", None, None), ("A", "intake", marker, None, None),
                 ("A", "scoring", "compare", marker, {"digest": marker, "verified": marker})]
        for args in calls:
            first = authorize_stage(*args)
            self.assertEqual(first, authorize_stage(*args))
            self.assertIn(first[0], (ALLOW, DENY))
            self.assertIn(first[1], REASONS)
            self.assertNotIn(marker, repr(first))

    def test_inputs_not_mutated(self):
        art = {"digest": _D1, "verified": True}
        authorize_stage("A", "delivery", "reopen", _D1, art)
        self.assertEqual(art, {"digest": _D1, "verified": True})