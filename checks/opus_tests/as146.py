"""AS-146 integration rehearsal: subject105.assess gating real subject18.pixel_budget.

Assumptions: PM injects globals subject105 and subject18; plan is {"count": n};
raw scratch is one slice at 2 bytes/pixel; identity/geometry stubs return only
{"ok": ...}. ADAPTER lists unspecified choices for PM review.
Unproved: reason-code values, absence of deep copies or dimension-proportional
allocation (not observable via the contracts), assess handling of malformed
pixels results (real dependency used), and any visual-review outcome. True
means eligible for separate review only; nothing here claims acceptance.
"""
import copy
import json
import math
import unittest

# ---- Adapter: unspecified choices, isolated for PM review -------------------
ADAPTER = {
    "plan_shape": "{'count': n}; no other plan keys assumed",
    "raw_scratch_bytes_per_pixel": 2,  # AS-018 says 'one raw slice'; 16-bit assumed
    "pixel_rejection_stage": "pixels",
    "subject18_reason": "str; specific codes unspecified, not asserted",
    "single_or_oversize_series_stage": ("input", "pixels"),  # AS-105 'bad count' ambiguous
    "limitations": (
        "deep-copy and allocation bounds cannot be observed through return values",
        "BaseException or malformed output from pixels not exercised with real dependency",
    ),
}
RESULT_KEYS = {"ok", "stage", "required_bytes"}
SYN_A, SYN_B = "synthetic.syntax.a", "synthetic.syntax.b"
SECRET = "SECRET-raw-detail-7f3"
AMPLE = 10 ** 12


def expected_bytes(rows, cols, n):
    """Independent derivation: 2 src + 4 scaled + 3x1 masks per voxel, plus raw slice."""
    plane = rows * cols
    return plane * n * (2 + 4 + 3) + plane * ADAPTER["raw_scratch_bytes_per_pixel"]


def _subject(name):
    s = globals().get(name)
    if s is None:
        raise AssertionError("PM must inject global " + name)
    return s


# ---- Compact synthetic fixtures ---------------------------------------------
def header(rows=4, cols=4, **over):
    h = {"Rows": rows, "Columns": cols, "BitsAllocated": 16, "BitsStored": 12,
         "HighBit": 11, "SamplesPerPixel": 1, "PixelRepresentation": 0,
         "PhotometricInterpretation": "MONOCHROME2", "RescaleSlope": 1.0,
         "RescaleIntercept": 0.0, "TransferSyntaxUID": SYN_A}
    h.update(over)
    return h


def series(n=3, rows=4, cols=4, **over):
    out = []
    for i in range(n):
        h = header(rows, cols, RescaleSlope=1.0 + i / 8, RescaleIntercept=-float(i))
        h.update(over)
        out.append(h)
    return out


class Halt(BaseException):
    pass


class Rig:
    """Recording identity/geometry stubs; pixels delegates to the real subject18."""

    def __init__(self, identity_result=None, geometry_result=None):
        self.calls = []
        self.id_res = {"ok": True} if identity_result is None else identity_result
        self.geo_res = {"ok": True} if geometry_result is None else geometry_result

    @staticmethod
    def _emit(res):
        if isinstance(res, BaseException):
            raise res
        return copy.deepcopy(res)

    def identity(self, plan, headers):
        self.calls.append(("identity", plan))
        return self._emit(self.id_res)

    def geometry(self, headers, count):
        self.calls.append(("geometry", count))
        return self._emit(self.geo_res)

    def pixels(self, headers, allowed, budget):
        self.calls.append(("pixels", budget))
        return _subject("subject18").pixel_budget(headers, allowed, budget)

    def names(self):
        return [c[0] for c in self.calls]

    def run(self, plan, headers, allowed, budget):
        return _subject("subject105").assess(
            plan, headers, allowed, budget,
            identity=self.identity, geometry=self.geometry, pixels=self.pixels)


class BudgetGateIntegration(unittest.TestCase):
    def assertResult(self, r, ok, stages, req):
        self.assertIs(type(r), dict)
        self.assertEqual(set(r), RESULT_KEYS)
        self.assertIs(r["ok"], ok)
        self.assertIn(r["stage"], (stages,) if isinstance(stages, str) else stages)
        self.assertIs(type(r["required_bytes"]), int)
        self.assertEqual(r["required_bytes"], req)

    def assertDirectReject(self, headers, allowed, budget):
        d = _subject("subject18").pixel_budget(headers, allowed, budget)
        self.assertIs(d["ok"], False)
        self.assertIsInstance(d["reason"], str)
        self.assertEqual(d["required_bytes"], 0)

    def test_exact_budget_reaches_visual_review_in_order(self):
        hs = series(3)
        hs[2]["NumberOfFrames"] = 1
        need = expected_bytes(4, 4, 3)
        self.assertEqual(need, 464)
        rig = Rig()
        r = rig.run({"count": 3}, hs, [SYN_B, SYN_A], need)
        self.assertResult(r, True, "visual_review", need)
        self.assertEqual(rig.names(), ["identity", "geometry", "pixels"])
        self.assertEqual(rig.calls[1][1], 3)
        big = expected_bytes(8192, 8192, 2)
        self.assertEqual(big, 8192 * 8192 * 20)
        r = Rig().run({"count": 2}, series(2, 8192, 8192), [SYN_A], big)
        self.assertResult(r, True, "visual_review", big)

    def test_scratch_threshold_blocks_review(self):
        hs, need = series(3), expected_bytes(4, 4, 3)
        without_scratch = need - 4 * 4 * ADAPTER["raw_scratch_bytes_per_pixel"]
        for budget in (need - 1, without_scratch):
            with self.subTest(budget=budget):
                rig = Rig()
                r = rig.run({"count": 3}, copy.deepcopy(hs), [SYN_A], budget)
                self.assertResult(r, False, "pixels", 0)
                self.assertEqual(rig.names(), ["identity", "geometry", "pixels"])
                d = _subject("subject18").pixel_budget(hs, [SYN_A], budget)
                self.assertIs(d["ok"], False)
                self.assertEqual(d["required_bytes"], need)

    def test_invalid_storage_stops_at_pixels(self):
        cases = [{"BitsAllocated": 8}, {"BitsStored": 17, "HighBit": 16},
                 {"HighBit": 12}, {"SamplesPerPixel": 3}, {"PixelRepresentation": 2},
                 {"PhotometricInterpretation": "MONOCHROME1"}, {"RescaleSlope": 0.0},
                 {"RescaleSlope": math.nan}, {"RescaleIntercept": math.inf},
                 {"NumberOfFrames": 2}, {"BitsStored": True, "HighBit": 0}]
        for over in cases:
            with self.subTest(over=repr(over)):
                hs = series(3, **over)
                r = Rig().run({"count": 3}, hs, [SYN_A], AMPLE)
                self.assertResult(r, False, ADAPTER["pixel_rejection_stage"], 0)
                self.assertDirectReject(hs, [SYN_A], AMPLE)
        mixed = series(3)
        mixed[1]["PixelRepresentation"] = 1
        r = Rig().run({"count": 3}, mixed, [SYN_A], AMPLE)
        self.assertResult(r, False, "pixels", 0)

    def test_syntax_rejections(self):
        mixed = series(3)
        mixed[2]["TransferSyntaxUID"] = SYN_B
        cases = [(series(3), [SYN_B]), (series(3), []), (mixed, [SYN_A]),
                 (series(3, TransferSyntaxUID=None), [SYN_A])]
        for hs, allowed in cases:
            with self.subTest(allowed=allowed):
                r = Rig().run({"count": 3}, hs, allowed, AMPLE)
                self.assertResult(r, False, "pixels", 0)
                self.assertDirectReject(hs, allowed, AMPLE)

    def test_malformed_dimensions_and_inputs(self):
        uneven = series(3)
        uneven[1]["Rows"] = 5
        for hs in (series(3, Rows=0), series(3, Columns=8193), series(3, Rows=True),
                   series(3, Rows="4"), uneven):
            with self.subTest(dims=(hs[0]["Rows"], hs[0]["Columns"])):
                r = Rig().run({"count": 3}, hs, [SYN_A], AMPLE)
                self.assertResult(r, False, "pixels", 0)
                self.assertDirectReject(hs, [SYN_A], AMPLE)
        for n in (1, 4097):
            with self.subTest(slices=n):
                r = Rig().run({"count": n}, series(n, 1, 1), [SYN_A], AMPLE)
                self.assertResult(r, False, ADAPTER["single_or_oversize_series_stage"], 0)
        for plan, budget in (({"count": 2}, AMPLE), ({"count": True}, AMPLE),
                             ({"count": "3"}, AMPLE), ({}, AMPLE), ({"count": 3}, 0),
                             ({"count": 3}, True), ({"count": 3}, -1), ({"count": 3}, 1.5)):
            with self.subTest(plan=repr(plan), budget=repr(budget)):
                rig = Rig()
                r = rig.run(plan, series(3), [SYN_A], budget)
                self.assertResult(r, False, "input", 0)
                self.assertEqual(rig.calls, [])

    def test_stub_failures_stop_early_without_leaks(self):
        bad = [{"ok": False}, {"ok": 1}, {"ok": "True"}, {}, None, [True],
               {"ok": False, "detail": SECRET}, ValueError(SECRET)]
        for stage, prefix in (("identity", ["identity"]),
                              ("geometry", ["identity", "geometry"])):
            for res in bad:
                with self.subTest(stage=stage, res=repr(res)):
                    rig = Rig(**{stage + "_result": res})
                    r = rig.run({"count": 3}, series(3), [SYN_A], AMPLE)
                    self.assertResult(r, False, stage, 0)
                    self.assertEqual(rig.names(), prefix)
                    self.assertNotIn(SECRET, json.dumps(r, default=repr))

    def test_base_exception_propagates(self):
        for kw in ("identity_result", "geometry_result"):
            with self.subTest(stub=kw):
                rig = Rig(**{kw: Halt(SECRET)})
                with self.assertRaises(Halt):
                    rig.run({"count": 3}, series(3), [SYN_A], AMPLE)
                self.assertNotIn("pixels", rig.names())