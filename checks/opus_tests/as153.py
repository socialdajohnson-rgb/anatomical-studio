"""AS-153 integration rehearsal: subject31.assess_freeze with subject116.authorize_stage.
Handoff assumptions: the PM injects both globals. Result key names, allow tokens and the
pre-freeze digest argument are guesses kept in Adapter for PM review. completed_runs may be
an int or a list. "Revision before freeze is invalid" is AS-153 policy and is not explicit
in AS-031.
Unproved: reason-code and next-stage values, the exact meaning of "verified" in delivery,
the exhaustive AS-116 table, and any runtime link between the two components.
authorize_stage is stateless, so it cannot detect a stale freeze; that gap is an expectedFailure."""
import copy
import hashlib
import json
import unittest


class Adapter:
    """PM review: every unspecified schema choice lives here and nowhere else."""
    FREEZE_KEYS = {"ok": "ok", "reason": "reason", "runs": "completed_runs",
                   "exposed": "reserved_exposed", "next": "next_stage"}
    STAGE_DECISION, STAGE_REASON = "decision", "reason"
    ALLOW_TOKENS = ("allow", "allowed", "permit", "permitted")
    NO_FREEZE = None  # digest arguments passed to authorize_stage before any freeze exists

    @classmethod
    def freeze(cls, raw):
        k = cls.FREEZE_KEYS
        runs = raw.get(k["runs"])
        return {"ok": raw.get(k["ok"]), "reason": raw.get(k["reason"]),
                "runs": len(runs) if isinstance(runs, (list, tuple)) else runs,
                "exposed": raw.get(k["exposed"]), "next": raw.get(k["next"])}

    @classmethod
    def allowed(cls, raw):
        d = raw.get(cls.STAGE_DECISION)
        return d is True or (isinstance(d, str) and d.lower() in cls.ALLOW_TOKENS)


def _hex(label):
    return hashlib.sha256(("as153-synthetic-" + label).encode()).hexdigest()


SRC = {c: _hex("src-" + c) for c in "ABC"}
F1, F2, ROGUE = _hex("freeze-1"), _hex("freeze-2"), _hex("rogue")
ALL_DIGESTS = tuple(SRC.values()) + (F1, F2, ROGUE)
INTAKE_OPS = ("inventory", "header", "visual_coverage")
DEV_OPS = ("calibrate", "segment", "render")
SCORE_OPS = ("segment", "render", "compare")


def sel():
    return [{"kind": "select", "case": c, "source": SRC[c]} for c in "ABC"]


def dev():
    return [{"kind": "develop", "case": c} for c in "AB"]


def frz(v):
    return [{"kind": "freeze", "version": v}]


def rev():
    return [{"kind": "revise"}]


def score(case, repeat, version, source=None):
    return {"kind": "score", "case": case, "repeat": repeat, "version": version,
            "source": SRC[case] if source is None else source}


def runs(version, cases="ABC"):
    return [score(c, r, version) for c in cases for r in (1, 2)]


class IntegrationBase(unittest.TestCase):
    def _no_leak(self, raw):
        dump = json.dumps(raw)  # must also be JSON-safe
        for d in ALL_DIGESTS:
            self.assertNotIn(d, dump)

    def assess(self, events):
        snapshot = copy.deepcopy(events)
        raw = subject31.assess_freeze(events)  # noqa: F821 (PM-injected global)
        self.assertEqual(events, snapshot, "assess_freeze must not mutate input")
        self.assertIsInstance(raw, dict)
        self._no_leak(raw)
        out = Adapter.freeze(raw)
        self.assertIsInstance(out["ok"], bool)
        self.assertTrue(isinstance(out["reason"], str) and out["reason"])
        return out

    def stage(self, slot, phase, op, fd=Adapter.NO_FREEZE, af=Adapter.NO_FREEZE):
        raw = subject116.authorize_stage(slot, phase, op, fd, af)  # noqa: F821
        self.assertIsInstance(raw, dict)
        self._no_leak(raw)
        self.assertTrue(isinstance(raw.get(Adapter.STAGE_REASON), str))
        return Adapter.allowed(raw)


class FreezeHistoryAndReservePolicy(IntegrationBase):
    def test_valid_six_runs_align_with_scoring_policy(self):
        base = sel() + dev() + frz(F1)
        all_runs = runs(F1)
        for k in range(1, 7):
            with self.subTest(completed=k):
                r = self.assess(base + all_runs[:k])
                self.assertEqual((r["ok"], r["runs"], r["exposed"]), (True, k, False))
        for c in "ABC":
            for op in SCORE_OPS:
                with self.subTest(case=c, op=op):
                    self.assertTrue(self.stage(c, "scoring", op, F1, F1))

    def test_C_intake_allowed_but_development_refused_in_both(self):
        for op in INTAKE_OPS:
            with self.subTest(phase="intake", op=op):
                self.assertTrue(self.stage("C", "intake", op))
        for op in DEV_OPS:
            with self.subTest(phase="development", op=op):
                self.assertFalse(self.stage("C", "development", op))
                self.assertTrue(self.stage("A", "development", op))
                self.assertFalse(self.stage("C", "intake", op))
        for label, events in {
            "develop C": sel() + [{"kind": "develop", "case": "C"}],
            "develop before C selected": sel()[:2] + dev()[:1],
            "score C before freeze": sel() + dev() + [score("C", 1, F1)],
            "freeze before B developed": sel() + dev()[:1] + frz(F1),
        }.items():
            with self.subTest(label):
                self.assertFalse(self.assess(events)["ok"])

    def test_revision_before_any_freeze_is_invalid(self):
        # AS-153 policy; AS-031 does not state it explicitly.
        for label, events in {"after select": sel() + rev(),
                              "after develop": sel() + dev() + rev(),
                              "empty history": rev()}.items():
            with self.subTest(label):
                self.assertFalse(self.assess(events)["ok"])

    def test_matching_stale_digests_pass_policy_but_history_refuses(self):
        history = sel() + dev() + frz(F1) + runs(F1) + rev() + dev() + frz(F2)
        # The stateless policy sees only matching digests, so it allows the stale freeze...
        self.assertTrue(self.stage("A", "scoring", "compare", F1, F1))
        # ...while the history-aware component refuses it.
        self.assertFalse(self.assess(history + [score("A", 1, F1)])["ok"])
        self.assertFalse(self.assess(sel() + dev() + frz(F1) + rev() + dev() + frz(F1))["ok"])
        self.assertFalse(self.assess(sel() + dev() + frz(F1) + rev() + frz(F2))["ok"])
        fresh = self.assess(history + [score("A", 1, F2)])
        self.assertEqual((fresh["ok"], fresh["runs"]), (True, 1))

    def test_exposed_reserve_cannot_be_reused_despite_matching_digests(self):
        exposed = sel() + dev() + frz(F1) + [score("C", 1, F1)] + rev() + dev() + frz(F2)
        r = self.assess(exposed)
        self.assertEqual((r["ok"], r["exposed"]), (True, True))
        self.assertTrue(self.stage("C", "scoring", "compare", F2, F2))
        self.assertFalse(self.assess(exposed + [score("C", 1, F2)])["ok"])
        still = self.assess(exposed + [score("A", 1, F2)])
        self.assertEqual((still["ok"], still["exposed"]), (True, True))
        # Control: revising before C is scored leaves the reserve unexposed and usable.
        clean = sel() + dev() + frz(F1) + [score("A", 1, F1)] + rev() + dev() + frz(F2)
        ctl = self.assess(clean + [score("C", 1, F2)])
        self.assertEqual((ctl["ok"], ctl["exposed"]), (True, False))

    def test_repeats_and_missing_evidence_fail_closed(self):
        base = sel() + dev() + frz(F1)
        no_version = score("B", 1, F1)
        del no_version["version"]
        no_source = score("B", 1, F1)
        del no_source["source"]
        for label, tail in {
            "duplicate repeat": [score("A", 1, F1), score("A", 1, F1)],
            "repeat 3": [score("A", 3, F1)],
            "wrong source": [score("B", 1, F1, source=SRC["A"])],
            "rogue version": [score("B", 1, ROGUE)],
            "uppercase version": [score("B", 1, F1.upper())],
            "missing version": [no_version],
            "missing source": [no_source],
            "extra key": [dict(score("B", 1, F1), note="x")],
        }.items():
            with self.subTest(label):
                self.assertFalse(self.assess(base + tail)["ok"])
        self.assertFalse(self.assess(sel() + [sel()[0]])["ok"])
        self.assertFalse(self.assess(sel()[:2] + [{"kind": "select", "case": "A", "source": ROGUE}])["ok"])

    def test_delivery_and_malformed_policy_inputs(self):
        for c in "ABC":
            with self.subTest(case=c):
                self.assertTrue(self.stage(c, "delivery", "reopen", F1, F1))
                self.assertFalse(self.stage(c, "delivery", "reopen", F1, F2))
                self.assertFalse(self.stage(c, "delivery", "compare", F1, F1))
                self.assertFalse(self.stage(c, "scoring", "reopen", F1, F1))
                self.assertFalse(self.stage(c, "scoring", "compare", F1, F2))
        for args in (("D", "scoring", "compare", F1, F1), ("c", "intake", "header"),
                     ("A", "audit", "inventory"), ("A", "intake", "unlock"),
                     ("A", "scoring", "compare", "0" * 63, "0" * 63)):
            with self.subTest(args=args[:3]):
                self.assertFalse(self.stage(*args))

    @unittest.expectedFailure
    def test_spec_gap_stage_policy_cannot_see_revision_history(self):
        # AS-116 receives no freeze history, so it cannot tell that F1 went stale after
        # a revision. The integrated policy requires a deny here, but the contract cannot
        # express it. This marks a real spec gap, not a hidden ordinary failure.
        self.assertFalse(self.stage("A", "scoring", "compare", F1, F1))