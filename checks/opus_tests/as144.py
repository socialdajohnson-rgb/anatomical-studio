"""AS-144 integration rehearsal: subject18.pixel_budget with subject113.rescale_bounds.
Handoff assumptions (PM review, see Adapter): PM injects globals subject18 and
subject113; a budget fits when required_bytes <= budget_bytes; raw slice scratch is
Rows*Columns*2 bytes; rescale_bounds key names; overflow is either returned with
ok False or raised as ValueError/OverflowError; admission requires both checks.
Unproved: no allocation proportional to dimensions, absence of IO, float32 fit for
values in the rounding band just above FLT_MAX, safety of reason codes beyond type."""
import copy
import math
import unittest

FLT_MAX = math.ldexp(2 - 2 ** -23, 127)  # largest finite float32, exact in double
SYNTAX = "SYNTH-TS-1"
ALLOWED = ("SYNTH-TS-1",)
ROWS, COLS = 4, 3


class Adapter:
    """PM REVIEW: every schema choice the two specs leave open lives here."""
    BUDGET_FITS_WHEN_EQUAL = True        # ok iff required_bytes <= budget_bytes
    SCRATCH_BYTES_PER_PIXEL = 2          # one raw slice at BitsAllocated=16
    BOUNDS_KEYS = {"ok": "ok", "reason": "reason", "min": "min_value",
                   "max": "max_value", "pairs": "distinct_transforms",
                   "fits": "fits_float32"}
    REJECT_EXCEPTIONS = (ValueError, OverflowError)

    @classmethod
    def bounds(cls, fn, headers):
        try:
            raw = fn(headers)
        except cls.REJECT_EXCEPTIONS as exc:
            return {"ok": False, "reason": str(exc), "raised": True}
        out = {"ok": bool(raw[cls.BOUNDS_KEYS["ok"]]),
               "reason": raw.get(cls.BOUNDS_KEYS["reason"]), "raised": False}
        if out["ok"]:
            for k in ("min", "max", "pairs", "fits"):
                out[k] = raw[cls.BOUNDS_KEYS[k]]
        return out


def header(bits, signed, slope=1.0, intercept=0.0):
    return {"Rows": ROWS, "Columns": COLS, "BitsAllocated": 16,
            "BitsStored": bits, "HighBit": bits - 1, "SamplesPerPixel": 1,
            "PixelRepresentation": 1 if signed else 0,
            "PhotometricInterpretation": "MONOCHROME2",
            "RescaleSlope": float(slope), "RescaleIntercept": float(intercept),
            "TransferSyntaxUID": SYNTAX}


def stack(bits, signed, transforms):
    return [header(bits, signed, s, c) for s, c in transforms]


def expected_bytes(headers):
    pixels = ROWS * COLS
    voxels = pixels * len(headers)
    return 2 * voxels + 4 * voxels + 3 * voxels + pixels * Adapter.SCRATCH_BYTES_PER_PIXEL


def expected_bounds(headers):
    lo_all, hi_all, pairs = math.inf, -math.inf, set()
    for h in headers:
        b = h["BitsStored"]
        if h["PixelRepresentation"]:
            lo, hi = -(2 ** (b - 1)), 2 ** (b - 1) - 1
        else:
            lo, hi = 0, 2 ** b - 1
        s, c = h["RescaleSlope"], h["RescaleIntercept"]
        lo_all = min(lo_all, s * lo + c)
        hi_all = max(hi_all, s * hi + c)
        pairs.add((s, c))
    fits = max(abs(lo_all), abs(hi_all)) <= FLT_MAX
    return lo_all, hi_all, len(pairs), fits


class ByteBudgetNumericRangeIntegration(unittest.TestCase):
    def setUp(self):
        g = globals()
        missing = [n for n in ("subject18", "subject113") if n not in g]
        if missing:
            self.fail("PM must inject globals: %s" % ", ".join(missing))
        self.pixel_budget = g["subject18"].pixel_budget
        self.rescale_bounds = g["subject113"].rescale_bounds

    def admit(self, headers, budget):
        before = copy.deepcopy(headers)
        b = self.pixel_budget(headers, list(ALLOWED), budget)
        r = Adapter.bounds(self.rescale_bounds, headers)
        self.assertEqual(headers, before, "inputs must not be mutated")
        self.assertIsInstance(b["required_bytes"], int)
        self.assertNotIsInstance(b["required_bytes"], bool)
        admitted = bool(b["ok"]) and r["ok"] and bool(r["fits"])
        return admitted, b, r

    def assert_bounds(self, r, headers):
        lo, hi, pairs, fits = expected_bounds(headers)
        self.assertTrue(r["ok"], r)
        self.assertTrue(math.isfinite(r["min"]) and math.isfinite(r["max"]))
        self.assertTrue(math.isclose(r["min"], lo, rel_tol=1e-12, abs_tol=1e-12))
        self.assertTrue(math.isclose(r["max"], hi, rel_tol=1e-12, abs_tol=1e-12))
        self.assertEqual(r["pairs"], pairs)
        self.assertIs(bool(r["fits"]), fits)

    def test_unsigned16_finite_double_beyond_float32_with_fitting_budget(self):
        hs = stack(16, False, [(1e35, 0.0), (1e35, 0.0), (2e35, -5.0)])
        need = expected_bytes(hs)
        self.assertEqual(need, 348)
        admitted, b, r = self.admit(hs, need)
        self.assertTrue(b["ok"])
        self.assertEqual(b["required_bytes"], need)
        self.assert_bounds(r, hs)
        self.assertGreater(r["max"], FLT_MAX)
        self.assertFalse(r["fits"])
        self.assertFalse(admitted, "range check must veto a fitting budget")

    def test_low_precision_per_slice_intercepts_signed_and_unsigned(self):
        cases = {"signed1": stack(1, True, [(1.0, -1e39), (1.0, 0.0), (1.0, 5e38)]),
                 "unsigned2": stack(2, False, [(0.5, -1e39), (0.5, 3.0)])}
        for name, hs in cases.items():
            with self.subTest(name):
                admitted, b, r = self.admit(hs, expected_bytes(hs) + 1000)
                self.assertTrue(b["ok"])
                self.assertEqual(b["required_bytes"], expected_bytes(hs))
                self.assert_bounds(r, hs)
                self.assertLess(r["min"], -FLT_MAX)
                self.assertFalse(r["fits"])
                self.assertFalse(admitted)

    def test_exact_float32_max_endpoint_fits_and_admits(self):
        cases = {"unsigned": stack(1, False, [(FLT_MAX, 0.0), (1.0, 0.0)]),
                 "signed": stack(1, True, [(FLT_MAX, 0.0), (FLT_MAX, 0.0)])}
        for name, hs in cases.items():
            with self.subTest(name):
                admitted, b, r = self.admit(hs, expected_bytes(hs))
                self.assertTrue(b["ok"])
                self.assert_bounds(r, hs)
                self.assertTrue(r["fits"])
                self.assertTrue(admitted)

    def test_budget_veto_even_when_range_fits(self):
        hs = stack(12, True, [(1.0, -1024.0), (0.5, 0.0)])
        need = expected_bytes(hs)
        admitted, b, r = self.admit(hs, need - 1)
        self.assertFalse(b["ok"])
        self.assertEqual(b["required_bytes"], need)
        self.assertIsInstance(b["reason"], str)
        self.assertTrue(b["reason"])
        self.assert_bounds(r, hs)
        self.assertTrue(r["fits"])
        self.assertFalse(admitted, "budget check must veto a fitting range")
        ok_admitted, ok_b, _ = self.admit(stack(12, True, [(1.0, -1024.0), (0.5, 0.0)]), need)
        self.assertEqual(ok_b["ok"], Adapter.BUDGET_FITS_WHEN_EQUAL)
        self.assertEqual(ok_admitted, Adapter.BUDGET_FITS_WHEN_EQUAL)

    def test_mixed_representation_rejected_by_budget(self):
        hs = stack(16, True, [(1.0, 0.0)]) + stack(16, False, [(1.0, 0.0)])
        admitted, b, _ = self.admit(hs, 10 ** 9)
        self.assertFalse(b["ok"])
        self.assertEqual(b["required_bytes"], 0)
        self.assertIsInstance(b["reason"], str)
        self.assertTrue(b["reason"])
        self.assertFalse(admitted)

    def test_double_overflow_rejected_with_fixed_error(self):
        reasons = []
        for slope in (1e305, 1e306):
            hs = stack(16, False, [(slope, 0.0), (1.0, 0.0)])
            self.assertTrue(math.isinf(slope * 65535))
            admitted, b, r = self.admit(hs, expected_bytes(hs))
            self.assertTrue(b["ok"], "finite slope is valid for the budget")
            self.assertFalse(r["ok"])
            self.assertIsInstance(r["reason"], str)
            self.assertTrue(r["reason"])
            self.assertFalse(admitted)
            reasons.append(r["reason"])
        self.assertEqual(reasons[0], reasons[1], "overflow error must be fixed")