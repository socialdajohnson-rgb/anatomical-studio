"""AS-147 integration rehearsal of subject105.assess with subject115.coverage.
Assumptions, isolated in Adapter for PM review: slots are A, B and C. Flags map each
organ to a view dict. For slot C, region keys map to view-state strings, plus a
strict bool defacing_preserved_chest. Coverage returns a dict with state and codes,
or a (state, codes) pair. A missing view counts as malformed and is rejected.
Unproved: that review-ready output and human observations describe the same synthetic
case. Also unproved: the code vocabulary and the slot names.
"""
import copy
import unittest

ORGANS = ("kidney_left", "kidney_right", "spleen")
VIEWS = ("axial", "coronal", "sagittal")
READY = {"ok": True, "stage": "visual_review", "required_bytes": 512}


class Adapter:
    """Unspecified schema choices, gathered for later PM review. Not an implementation."""
    SLOTS = ("A", "B", "C")
    REGION_SLOT = "C"
    REGIONS = ("chest", "abdomen", "pelvis")
    DEFACING = "defacing_preserved_chest"
    STATES = ("pending", "reject", "ready_for_manager")

    @staticmethod
    def flags(slot, view_state="complete", region_state="complete", defacing=True):
        built = {organ: {view: view_state for view in VIEWS} for organ in ORGANS}
        if slot == Adapter.REGION_SLOT:
            for region in Adapter.REGIONS:
                built[region] = region_state
            built[Adapter.DEFACING] = defacing
        return built

    @staticmethod
    def outcome(raw):
        if isinstance(raw, dict) and {"state", "codes"} <= set(raw):
            state, codes = raw["state"], raw["codes"]
        elif isinstance(raw, tuple) and len(raw) == 2:
            state, codes = raw
        else:
            raise AssertionError("coverage result shape not recognised by adapter")
        if not isinstance(codes, (list, tuple)):
            raise AssertionError("coverage codes are not a sequence")
        return state, list(codes)


def _subject(number):
    found = globals().get("subject%d" % number)
    if found is None:
        raise AssertionError("PM must inject global subject%d" % number)
    return found


def technical_case():
    return {"plan": {"count": 3},
            "headers": [{"index": i, "syntax": "syn-a"} for i in range(3)],
            "allowed": ("syn-a",), "budget": 4096}


def stubs(calls, **override):
    replies = {"identity": {"ok": True}, "geometry": {"ok": True},
               "pixels": {"ok": True, "required_bytes": 512}}
    replies.update(override)

    def reply(name):
        calls.append(name)
        value = replies[name]
        if isinstance(value, BaseException):
            raise value
        return copy.deepcopy(value)
    return {"identity": lambda plan, headers: reply("identity"),
            "geometry": lambda headers, count: reply("geometry"),
            "pixels": lambda headers, syntaxes, budget: reply("pixels")}


class Halt(BaseException):
    pass


class ReviewReadinessIntegration(unittest.TestCase):
    def setUp(self):
        self.assess = _subject(105).assess
        self.coverage = _subject(115).coverage
        self.case = technical_case()
        self.calls = []

    def run_assess(self, plan=None, budget=None, **override):
        c = self.case
        return self.assess(c["plan"] if plan is None else plan, c["headers"], c["allowed"],
                           c["budget"] if budget is None else budget,
                           **stubs(self.calls, **override))

    def screen(self, slot, flags):
        state, codes = Adapter.outcome(self.coverage(slot, copy.deepcopy(flags)))
        self.assertIn(state, Adapter.STATES)
        self.assertTrue(all(isinstance(code, str) for code in codes))
        self.assertEqual(codes, sorted(codes))
        return state, codes

    def assert_not_ready(self, slot, flags):
        state, codes = self.screen(slot, flags)
        self.assertNotEqual(state, "ready_for_manager", (slot, flags))
        return state, codes

    def test_review_ready_result_is_exact_and_ordered(self):
        result = self.run_assess()
        self.assertEqual(result, READY)
        self.assertIs(result["ok"], True)
        self.assertIs(type(result["required_bytes"]), int)
        self.assertEqual(self.calls, ["identity", "geometry", "pixels"])

    def test_review_ready_supplies_no_human_observation(self):
        result = self.run_assess()
        self.assertEqual(result, READY)
        snapshot = copy.deepcopy(result)
        for slot in Adapter.SLOTS:
            with self.subTest(slot=slot):
                self.assert_not_ready(slot, result)
                self.assert_not_ready(slot, {})
                self.assert_not_ready(slot, {"visual_review": True, "stage": result["stage"]})
                smuggled = dict(Adapter.flags(slot), **result)
                self.assert_not_ready(slot, smuggled)
        self.assertEqual(result, snapshot)

    def test_incomplete_and_missing_views_reject_despite_review_ready(self):
        self.assertEqual(self.run_assess(), READY)
        for slot in Adapter.SLOTS:
            incomplete = Adapter.flags(slot)
            incomplete["spleen"]["sagittal"] = "incomplete"
            missing_view = Adapter.flags(slot)
            del missing_view["kidney_left"]["coronal"]
            missing_organ = Adapter.flags(slot)
            del missing_organ["kidney_right"]
            for label, flags in (("incomplete", incomplete), ("missing_view", missing_view),
                                 ("missing_organ", missing_organ)):
                with self.subTest(slot=slot, case=label):
                    state, codes = self.screen(slot, flags)
                    self.assertEqual(state, "reject")
                    self.assertTrue(codes)

    def test_uncertain_reserve_stays_pending(self):
        self.assertEqual(self.run_assess(), READY)
        for slot in Adapter.SLOTS:
            with self.subTest(slot=slot):
                unknown = Adapter.flags(slot)
                unknown["kidney_left"]["axial"] = "unknown"
                self.assertEqual(self.screen(slot, unknown)[0], "pending")
                mixed = copy.deepcopy(unknown)
                mixed["spleen"]["coronal"] = "incomplete"
                self.assertEqual(self.screen(slot, mixed)[0], "reject")
        region_unknown = Adapter.flags("C", region_state="unknown")
        self.assertEqual(self.screen("C", region_unknown)[0], "pending")

    def test_explicit_human_observation_is_the_only_positive_path(self):
        # Both gates pass here. Combined acceptance remains a PM decision, not asserted.
        self.assertEqual(self.run_assess(), READY)
        for slot in Adapter.SLOTS:
            with self.subTest(slot=slot):
                state, _ = self.screen(slot, Adapter.flags(slot))
                self.assertEqual(state, "ready_for_manager")

    def test_slot_c_controls_contradictions_and_attempted_signoff(self):
        for forged in (1, "true", "yes", None, False):
            with self.subTest(defacing=forged):
                self.assert_not_ready("C", Adapter.flags("C", defacing=forged))
        no_defacing = Adapter.flags("C")
        del no_defacing[Adapter.DEFACING]
        self.assert_not_ready("C", no_defacing)
        contradictory = Adapter.flags("C")
        contradictory["chest"] = "incomplete"
        self.assertEqual(self.screen("C", contradictory)[0], "reject")
        self.assert_not_ready("A", Adapter.flags("C"))
        for extra in ({"auto_signoff": True}, {"source": "automatic"}, {"note": "ECHO-7f3"}):
            with self.subTest(extra=extra):
                _, codes = self.assert_not_ready("B", dict(Adapter.flags("B"), **extra))
                self.assertFalse(any("ECHO" in code for code in codes))
        for bad_value in ("Complete", True, "", None):
            loose = Adapter.flags("A")
            loose["kidney_right"]["axial"] = bad_value
            self.assert_not_ready("A", loose)
        state, codes = self.screen("ECHO-slot", Adapter.flags("A"))
        self.assertEqual(state, "reject")
        self.assertFalse(any("ECHO" in code for code in codes))

    def test_technical_failures_stop_early_without_leakage(self):
        cases = [
            ("identity", ["identity"], {"identity": RuntimeError("TOKEN-leak-identity")}, {}),
            ("identity", ["identity"], {"identity": {"ok": "true"}}, {}),
            ("identity", ["identity"], {"identity": None}, {}),
            ("geometry", ["identity", "geometry"], {"geometry": {"ok": 1}}, {}),
            ("pixels", ["identity", "geometry", "pixels"],
             {"pixels": {"ok": True, "required_bytes": 9999, "raw": "TOKEN-raw"}}, {}),
            ("pixels", ["identity", "geometry", "pixels"],
             {"pixels": {"ok": True, "required_bytes": 0}}, {}),
            ("pixels", ["identity", "geometry", "pixels"],
             {"pixels": {"ok": True, "required_bytes": True}}, {}),
            ("input", [], {}, {"plan": {"count": 4}}),
            ("input", [], {}, {"plan": {"count": True}}),
            ("input", [], {}, {"plan": {}}),
            ("input", [], {}, {"budget": 0}),
            ("input", [], {}, {"budget": True}),
        ]
        for stage, expected_calls, override, inputs in cases:
            with self.subTest(stage=stage, override=override, inputs=inputs):
                self.calls = []
                result = self.run_assess(**inputs, **override)
                self.assertEqual(result, {"ok": False, "stage": stage, "required_bytes": 0})
                self.assertEqual(self.calls, expected_calls)
                self.assertNotIn("TOKEN", repr(result))
        self.calls = []
        with self.assertRaises(Halt):
            self.run_assess(geometry=Halt())

    def test_gate_binding_is_not_expressible_by_contract(self):
        self.skipTest("Limitation: coverage(slot, flags) has no case reference or "
                      "assessment input. The contract cannot prove that a "
                      "ready_for_manager screening and a visual_review result concern "
                      "the same synthetic case, nor that a failed assessment blocks "
                      "screening. The PM must bind the two gates outside both modules.")