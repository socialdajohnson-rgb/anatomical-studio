"""AS-158 integration rehearsal for subject115.coverage and subject116.authorize_stage
(globals injected by PM). Handoff assumptions, all isolated in ADAPTER for PM review:
results are mappings or 2-tuples; flags are flat keys organ_view plus chest/abdomen/pelvis
region values; the defacing flag is strictly boolean True; reserve slot is C; a valid freeze
is a 64-char lowercase hex digest equal to artifact_freeze; decisions are allow/deny.
Unproved: coverage readiness gating authorization (no shared input), reason vocabulary,
freeze format and side-effect freedom beyond input non-mutation. No acceptance claimed."""
import copy
import hashlib
import json
import unittest

# ---- Adapter: every unspecified schema choice, for later PM review -------------------
ADAPTER = {
    "state_key": "state", "codes_key": "codes",            # coverage result keys
    "decision_key": "decision", "reason_key": "reason",    # authorize_stage result keys
    "allow": "allow", "deny": "deny",
    "ready": "ready_for_manager", "pending": "pending", "reject": "reject",
    "flag_key": "{organ}_{view}",                          # flat observation keys
    "regions": ("chest", "abdomen", "pelvis"),             # C-only, same value vocabulary
    "defacing_key": "defacing_preserved_chest",            # strict affirmative is True
    "reserve_slot": "C",
}
ORGANS = ("kidney_left", "kidney_right", "spleen")
VIEWS = ("axial", "coronal", "sagittal")
SENTINEL = "zz-SENTINEL-4471-free-text"


def _field(result, key, index):
    if isinstance(result, tuple):
        return result[index]
    return result[ADAPTER[key]]


def cover(slot, flags):
    snapshot = copy.deepcopy(flags)
    result = subject115.coverage(slot, flags)  # noqa: F821 (PM-injected)
    return result, snapshot


def authorize(slot, phase, op, freeze, artifact):
    wrapper = {"digest":artifact,"verified":True} if artifact is not None else None
    return subject116.authorize_stage(slot, phase, op, freeze, wrapper)  # noqa: F821


def digest(tag):
    return hashlib.sha256(("synthetic-" + tag).encode()).hexdigest()


def flags_for(slot, drop=(), **over):
    """Fresh, fully complete synthetic observation set; never shared between tests."""
    flags = {ADAPTER["flag_key"].format(organ=o, view=v): "complete"
             for o in ORGANS for v in VIEWS}
    if slot == "C":
        flags.update({r: "complete" for r in ADAPTER["regions"]})
        flags[ADAPTER["defacing_key"]] = True
    flags.update(over)
    for key in drop:
        flags.pop(key, None)
    nested = {o:{} for o in ORGANS}
    for o in ORGANS:
        for v in VIEWS:
            key = ADAPTER["flag_key"].format(organ=o,view=v)
            if key in flags:
                nested[o][v] = flags.pop(key)
    return {**nested,**flags}


class ReserveScreeningIntegration(unittest.TestCase):
    def setUp(self):
        self.d = digest("frozen-v1")
        self.other = digest("frozen-v2")
        self.C = ADAPTER["reserve_slot"]

    # -- shared assertions ------------------------------------------------------------
    def assertDecision(self, result, expected, msg=None):
        self.assertEqual(_field(result, "decision_key", 0), ADAPTER[expected], msg)
        reason = _field(result, "reason_key", 1)
        self.assertIsInstance(reason, str, msg)
        self.assertNotIn(SENTINEL, json.dumps(result, default=repr), msg)

    def assertState(self, slot, flags, expected=None, not_state=None, msg=None):
        result, snapshot = cover(slot, flags)
        state = _field(result, "state_key", 0)
        codes = list(_field(result, "codes_key", 1))
        self.assertIn(state, (ADAPTER["ready"], ADAPTER["pending"], ADAPTER["reject"]), msg)
        if expected:
            self.assertEqual(state, ADAPTER[expected], msg)
        if not_state:
            self.assertNotEqual(state, ADAPTER[not_state], msg)
        self.assertEqual(codes, sorted(codes), msg)
        for code in codes:
            self.assertTrue(isinstance(code, str) and code and code.isascii()
                            and code == code.upper()
                            and all(ch.isalnum() or ch == "_" for ch in code), msg)
        self.assertNotIn(SENTINEL, json.dumps(result, default=repr), msg)
        self.assertEqual(flags, snapshot, "coverage must not mutate its input")
        return state, codes

    # -- 1. positive + negative: intake review does not unlock reserve work ------------
    def test_intake_visual_coverage_allowed_without_reserve_render_or_segment(self):
        for slot in ("A", "B", "C"):
            self.assertDecision(authorize(slot, "intake", "visual_coverage", None, None),
                                "allow", slot)
        self.assertState(self.C, flags_for(self.C), expected="ready")
        for phase in ("intake", "development"):
            for op in ("segment", "render"):
                for freeze in ((None, None), (self.d, self.d)):
                    self.assertDecision(authorize(self.C, phase, op, *freeze), "deny",
                                        f"{phase}/{op}/{freeze[0] is not None}")
        self.assertDecision(authorize("A", "development", "render", None, None), "allow")

    # -- 2. missing or mismatched freeze blocks scoring on the reserve -----------------
    def test_scoring_reserve_requires_valid_matching_freeze(self):
        for op in ("segment", "render", "compare"):
            self.assertDecision(authorize(self.C, "scoring", op, self.d, self.d), "allow", op)
            for freeze, artifact in ((None, None), ("", ""), (self.d, None),
                                     (None, self.d), (self.d, self.other),
                                     (self.d[:16], self.d[:16]),       # adapter: 64-hex
                                     ("not-a-digest", "not-a-digest")):
                self.assertDecision(authorize(self.C, "scoring", op, freeze, artifact),
                                    "deny", f"{op}/{freeze!r}/{artifact!r}")

    # -- 3. wrong phase and unknown stages -------------------------------------------
    def test_wrong_phase_and_unknown_stages_denied(self):
        self.assertDecision(authorize(self.C, "delivery", "reopen", self.d, self.d), "allow")
        self.assertDecision(authorize(self.C, "delivery", "reopen", self.d, self.other), "deny")
        cases = [(self.C, "delivery", "render"), (self.C, "delivery", "segment"),
                 (self.C, "intake", "compare"), (self.C, "intake", "reopen"),
                 (self.C, "development", "calibrate"), (self.C, "scoring", "reopen"),
                 ("A", "delivery", "compare"), (self.C, "Intake", "visual_coverage"),
                 (self.C, "review", "visual_coverage"), (self.C, "intake", "Visual_Coverage"),
                 (self.C, "intake", "unlock"), (self.C, SENTINEL, "render"),
                 (self.C, "scoring", SENTINEL)]
        for slot, phase, op in cases:
            self.assertDecision(authorize(slot, phase, op, self.d, self.d), "deny",
                                f"{phase}/{op}")

    # -- 4. malformed slots are refused by both components without echo ---------------
    def test_malformed_slot_rejected_without_echo(self):
        for slot in ("D", "c", "", None, "C ", ["C"], 3, SENTINEL):
            self.assertDecision(authorize(slot, "intake", "visual_coverage", None, None),
                                "deny", repr(slot))
            self.assertState(slot, flags_for("C"), expected="reject", msg=repr(slot))

    # -- 5. incomplete observations always reject ------------------------------------
    def test_any_incomplete_observation_rejects(self):
        for slot in ("A", "C"):
            for organ in ORGANS:
                for view in VIEWS:
                    key = ADAPTER["flag_key"].format(organ=organ, view=view)
                    self.assertState(slot, flags_for(slot, **{key: "incomplete"}),
                                     expected="reject", msg=f"{slot}/{key}")
        for region in ADAPTER["regions"]:
            self.assertState(self.C, flags_for(self.C, **{region: "incomplete"}),
                             expected="reject", msg=region)
        mixed = flags_for(self.C, spleen_axial="unknown", kidney_left_coronal="incomplete")
        self.assertState(self.C, mixed, expected="reject", msg="unknown+incomplete")

    # -- 6. unknown observations stay pending, never ready ---------------------------
    def test_unknown_observation_stays_pending(self):
        for slot in ("B", "C"):
            for key in ("kidney_right_sagittal", "spleen_coronal"):
                self.assertState(slot, flags_for(slot, **{key: "unknown"}),
                                 expected="pending", msg=f"{slot}/{key}")
        for region in ADAPTER["regions"]:
            self.assertState(self.C, flags_for(self.C, **{region: "unknown"}),
                             expected="pending", msg=region)

    # -- 7. missing, empty, extra, contradictory and auto-signoff inputs ---------------
    def test_missing_extra_and_autosignoff_never_ready(self):
        self.assertState(self.C, {}, expected="reject", msg="empty")
        self.assertState("A", flags_for("A", drop=("spleen_sagittal",)), expected="reject")
        for region in ADAPTER["regions"]:
            self.assertState(self.C, flags_for(self.C, drop=(region,)), expected="reject")
        deface = ADAPTER["defacing_key"]
        self.assertState(self.C, flags_for(self.C, drop=(deface,)), not_state="ready")
        for value in (False, None, "true", "yes", "True", "complete"):
            self.assertState(self.C, flags_for(self.C, **{deface: value}),
                             not_state="ready", msg=repr(value))
        variants = [flags_for("A", manager_signoff=True), flags_for("A", auto_ready=True),
                    flags_for(self.C, state="ready_for_manager"),
                    flags_for("A", note=SENTINEL), flags_for("A", spleen_axial="Complete"),
                    flags_for("A", spleen_axial=SENTINEL), flags_for("A", spleen_axial=None),
                    flags_for("A", spleen_axial=True), flags_for("A", spleen_axial=""),
                    flags_for(self.C, chest="inferred")]
        for flags in variants:
            self.assertState(flags.get("chest") and self.C or "A", flags,
                             not_state="ready", msg=sorted(flags))

    # -- 8. contract limitation, stated rather than faked ----------------------------
    def test_limitation_coverage_readiness_does_not_reach_authorization(self):
        self.assertState("C",flags_for("C",spleen_axial="unknown"),expected="pending")
        # Stage permission alone cannot prove that coverage was reviewed.
        self.assertDecision(authorize("C","scoring","render",self.d,self.d),"allow")
