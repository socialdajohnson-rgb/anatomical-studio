"""AS-100 admission rehearsal: subject16.choose -> subject17.verify_identity ->
subject18.pixel_budget over subject29.make_case synthetic cases.
Handoff assumptions: PM injects reviewed subjectNN globals; reason codes are
opaque non-empty strings; catalog rows are test-side and aligned to the
generated plan by rank only; budget equality semantics are not asserted.
Unproved: age, geometric consistency, visual coverage, decoded pixels,
real-data behaviour, exact reason vocabularies and make_case self-tests.
The chain's blindness to external-control faults is a marked expectedFailure.
"""
import copy
import json
import random
import unittest

ALLOWED = ("1.2.840.10008.1.2.1",)
GENEROUS = 2 ** 62
STAGES = ("choose", "identity", "budget")
IDENTITY_FAULTS = ("missing", "duplicate", "mixed_frame", "scout", "multiframe")
# Controls no contract in this chain can express; they must stay outside it.
EXTERNAL_CONTROLS = {
    "age": ("unknown_age",),
    "geometric_consistency": ("shift", "inconsistent_spacing"),
    "visual_coverage": (),  # no fault or contract represents coverage at all
}


def _case(fault=None, seed=7):
    return subject29.make_case(fault=fault, seed=seed)  # noqa: F821


def _row(rank, series, subject):
    return {"rank": rank, "series": series, "subject": subject,
            "bytes": 4096, "images": 12, "note": "extra-field-ignored"}


def _order(case_series, at):
    """AB pool of four rows with the generated plan series at rank `at`."""
    series = ["SYN-SER-AB1", "SYN-SER-AB2", "SYN-SER-AB3", "SYN-SER-AB4"]
    series[at - 1] = case_series
    subjects = ["SYN-SUBJ-ONE", "SYN-SUBJ-ONE", "SYN-SUBJ-TWO", "SYN-SUBJ-THREE"]
    ab = [_row(i + 1, s, p) for i, (s, p) in enumerate(zip(series, subjects))]
    return {"pools": {"AB": ab, "C": [_row(1, "SYN-SER-C1", "SYN-SUBJ-FOUR")]}}


def _h(slot, rank, outcome):
    return {"slot": slot, "rank": rank, "outcome": outcome}


def _expected_bytes(headers):
    rows, cols = headers[0]["Rows"], headers[0]["Columns"]
    return rows * cols * len(headers) * (2 + 4 + 3) + rows * cols * 2


def _admit(order, slot, history, case, budget, allowed=ALLOWED):
    """Run the stages in sequence, stopping at the first rejection."""
    res = {"choose": subject16.choose(order, slot, history)}  # noqa: F821
    if not res["choose"]["ok"]:
        return "selection", res
    pool = order["pools"]["C" if slot == "C" else "AB"]
    if pool[res["choose"]["rank"] - 1]["series"] != case["plan"]["SeriesInstanceUID"]:
        return "alignment", res
    res["identity"] = subject17.verify_identity(  # noqa: F821
        case["plan"], case["headers"])
    if not res["identity"]["ok"]:
        return "identity", res
    res["budget"] = subject18.pixel_budget(  # noqa: F821
        case["headers"], allowed, budget)
    return ("admitted" if res["budget"]["ok"] else "budget"), res


def _tokens(order, case):
    toks = {case["plan"].get("SeriesInstanceUID"), case["plan"].get("StudyInstanceUID")}
    for pool in order["pools"].values():
        toks |= {r["series"] for r in pool} | {r["subject"] for r in pool}
    for hdr in case["headers"]:
        if isinstance(hdr, dict):
            toks |= {hdr.get("SOPInstanceUID"), hdr.get("FrameOfReferenceUID")}
    return {t for t in toks if isinstance(t, str) and len(t) >= 6}


class AdmissionRehearsal(unittest.TestCase):

    def assertNoEcho(self, results, tokens):
        text = json.dumps(results, sort_keys=True, default=repr)
        for tok in tokens:
            self.assertNotIn(tok, text)

    def assertRefusal(self, result, keys):
        self.assertEqual(set(result), keys)
        self.assertIs(result["ok"], False)
        self.assertIsInstance(result["reason"], str)
        self.assertTrue(result["reason"])

    def test_first_eligible_admits_clean_case_without_side_effects(self):
        rng = random.getstate()
        case, again = _case(), _case()
        self.assertEqual(random.getstate(), rng)
        self.assertEqual(case, again)
        self.assertIs(case["expected_pass"], True)
        order = _order(case["plan"]["SeriesInstanceUID"], 1)
        need = _expected_bytes(case["headers"])
        snapshot = copy.deepcopy((order, case))
        stage, res = _admit(order, "A", [], case, need * 2)
        self.assertEqual(stage, "admitted")
        self.assertEqual(tuple(res), STAGES)
        self.assertEqual(set(res["choose"]), {"ok", "rank", "reason"})
        self.assertEqual(res["choose"]["rank"], 1)
        self.assertEqual(res["identity"], {"ok": True, "reasons": [], "count": 12})
        self.assertTrue({"ok", "reason", "required_bytes"} <= set(res["budget"]))
        self.assertEqual(res["budget"]["required_bytes"], need)
        self.assertEqual(snapshot, (order, case))
        self.assertNoEcho(res, _tokens(order, case))

    def test_fallback_skips_tried_subject_and_admits(self):
        case = _case(seed=11)
        order = _order(case["plan"]["SeriesInstanceUID"], 3)
        for slot, history in (("A", [_h("A", 1, "rejected")]),
                              ("B", [_h("A", 1, "accepted")])):
            with self.subTest(slot=slot):
                stage, res = _admit(order, slot, history, case, GENEROUS)
                self.assertEqual(res["choose"]["rank"], 3)
                self.assertEqual(stage, "admitted")
                self.assertNoEcho(res, _tokens(order, case))

    def test_selection_refusal_stops_before_identity(self):
        case = _case()
        order = _order(case["plan"]["SeriesInstanceUID"], 1)
        refusals = {
            "out_of_order": ("B", []),
            "fabricated_skip": ("A", [_h("A", 2, "rejected")]),
            "two_rejections": ("A", [_h("A", 1, "rejected"), _h("A", 3, "rejected")]),
            "duplicate_accept": ("B", [_h("A", 1, "accepted"), _h("A", 3, "accepted")]),
            "exhausted": ("C", [_h("A", 1, "accepted"), _h("B", 3, "accepted"),
                                _h("C", 1, "rejected")]),
            "malformed_history": ("A", [{"slot": "A"}]),
        }
        for name, (slot, history) in refusals.items():
            with self.subTest(name):
                stage, res = _admit(order, slot, copy.deepcopy(history), case, GENEROUS)
                self.assertEqual(stage, "selection")
                self.assertEqual(tuple(res), ("choose",))
                self.assertRefusal(res["choose"], {"ok", "rank", "reason"})
                self.assertIsNone(res["choose"]["rank"])
                self.assertNoEcho(res, _tokens(order, case))

    def test_identity_refusal_stops_before_budget(self):
        for fault in IDENTITY_FAULTS:
            with self.subTest(fault):
                case = _case(fault)
                self.assertIs(case["expected_pass"], False)
                order = _order(case["plan"]["SeriesInstanceUID"], 1)
                stage, res = _admit(order, "A", [], case, GENEROUS)
                self.assertEqual(stage, "identity")
                self.assertEqual(tuple(res), ("choose", "identity"))
                ident = res["identity"]
                self.assertEqual(set(ident), {"ok", "reasons", "count"})
                self.assertIs(ident["ok"], False)
                self.assertTrue(ident["reasons"])
                self.assertEqual(ident["reasons"], sorted(set(ident["reasons"])))
                self.assertIs(type(ident["count"]), int)
                self.assertNoEcho(res, _tokens(order, case))

    def test_budget_refusal_is_last_stage(self):
        clean = _case()
        need = _expected_bytes(clean["headers"])
        scenarios = (
            ("over_budget", clean, ALLOWED, need - 1, need),
            ("zero_scale", _case("zero_scale"), ALLOWED, GENEROUS, 0),
            ("syntax_not_allowed", clean, ("1.2.840.10008.1.2",), GENEROUS, 0),
        )
        for name, case, allowed, budget, required in scenarios:
            with self.subTest(name):
                order = _order(case["plan"]["SeriesInstanceUID"], 1)
                stage, res = _admit(order, "A", [], case, budget, allowed)
                self.assertEqual(stage, "budget")
                self.assertEqual(tuple(res), STAGES)
                self.assertTrue(res["identity"]["ok"])
                self.assertIs(res["budget"]["ok"], False)
                self.assertEqual(res["budget"]["required_bytes"], required)
                self.assertNoEcho(res, _tokens(order, case))

    def test_external_controls_reach_admission(self):
        """Records that age and geometry faults pass every contract in this chain."""
        for control, faults in EXTERNAL_CONTROLS.items():
            for fault in faults:
                with self.subTest(control=control, fault=fault):
                    case = _case(fault)
                    self.assertIs(case["expected_pass"], False)
                    order = _order(case["plan"]["SeriesInstanceUID"], 1)
                    stage, _ = _admit(order, "A", [], case, GENEROUS)
                    self.assertEqual(stage, "admitted")

    @unittest.expectedFailure
    def test_spec_gap_chain_rejects_every_failing_fixture(self):
        """Spec gap: no contract checks age, geometry or coverage."""
        admitted = []
        for faults in EXTERNAL_CONTROLS.values():
            for fault in faults:
                case = _case(fault)
                order = _order(case["plan"]["SeriesInstanceUID"], 1)
                if _admit(order, "A", [], case, GENEROUS)[0] == "admitted":
                    admitted.append(fault)
        self.assertEqual(admitted, [])