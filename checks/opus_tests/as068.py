import unittest
import itertools
import copy
import random

# Synthetic regression suite for contract AS-018 (pixel_budget). Uses only
# global `subject` injected by the manager. All values are fabricated.
#
# Independently derived estimate (lower-bound preflight):
#   per voxel: 2 (source) + 4 (scaled) + 3*1 (masks) = 9 bytes
#   raw slice scratch: Rows*Columns*2 bytes (BitsAllocated=16 -> 2 bytes)
#   required = R*C*(9*N + 2)
# Ambiguity: "comparing with budget" is read as ok iff required <= budget,
# so budget == required passes and required-1 fails.
# Ambiguity: over-budget but well-formed input is not "invalid", so
# required_bytes is still the computed integer there; malformed input -> 0.

SYN = "9.9.9.1"
ALLOWED = ("9.9.9.1", "9.9.9.2")
BIG = 10 ** 15


def req(r, c, n):
    return r * c * (9 * n + 2)


def hdr(r=2, c=3, bs=12, pr=0, slope=1.0, icpt=0.0, syn=SYN):
    return {"Rows": r, "Columns": c, "BitsAllocated": 16, "BitsStored": bs,
            "HighBit": bs - 1, "SamplesPerPixel": 1,
            "PixelRepresentation": pr,
            "PhotometricInterpretation": "MONOCHROME2",
            "RescaleSlope": slope, "RescaleIntercept": icpt,
            "TransferSyntaxUID": syn}


def series(n=3, **kw):
    return [hdr(**kw) for _ in range(n)]


def run(headers, budget, allowed=ALLOWED):
    return subject.pixel_budget(headers, list(allowed), budget)


class _Base(unittest.TestCase):
    def check_valid(self, res, ok, expected, tag):
        self.assertIsInstance(res, dict, tag)
        self.assertIs(res.get("ok"), ok, tag)
        rb = res.get("required_bytes")
        self.assertTrue(type(rb) is int, tag)
        self.assertEqual(rb, expected, tag)
        self.assertIsInstance(res.get("reason"), str, tag)

    def check_invalid(self, res, tag):
        self.assertIsInstance(res, dict, tag)
        self.assertIs(res.get("ok"), False, tag)
        rb = res.get("required_bytes")
        self.assertTrue(type(rb) is int and rb == 0, tag)
        reason = res.get("reason")
        self.assertTrue(isinstance(reason, str) and reason, tag)


class GridSweepAtLimit(_Base):
    def test_control_and_one_byte_below(self):
        # Passing control plus boundary: 4*4*3*2 = 96 calls.
        for i, (r, c, n) in enumerate(itertools.product(
                (1, 2, 3, 7), (1, 2, 5, 8), (2, 3, 5))):
            need = req(r, c, n)
            self.check_valid(run(series(n, r=r, c=c), need), True, need,
                             "limit#%d" % i)
            self.check_valid(run(series(n, r=r, c=c), need - 1), False,
                             need, "below#%d" % i)

    def test_linear_scaling_in_slices_and_area(self):
        rng = random.Random(6801)
        for i in range(40):
            r, c = rng.randint(1, 40), rng.randint(1, 40)
            n = rng.randint(2, 30)
            a = run(series(n, r=r, c=c), BIG)["required_bytes"]
            b = run(series(n + 1, r=r, c=c), BIG)["required_bytes"]
            self.assertEqual(b - a, 9 * r * c, "slope#%d" % i)
            d = run(series(n, r=2 * r, c=c), BIG)["required_bytes"]
            self.assertEqual(d, 2 * a, "area#%d" % i)

    def test_options_do_not_change_estimate(self):
        # Per-slice rescale, representation, BitsStored, frames=1, allowed
        # alternate syntax, and unrelated fake fields must not matter.
        rng = random.Random(6802)
        for i in range(30):
            r, c, n = rng.randint(1, 9), rng.randint(1, 9), rng.randint(2, 6)
            bs, pr = rng.randint(1, 16), rng.randint(0, 1)
            hs = series(n, r=r, c=c, bs=bs, pr=pr, syn=ALLOWED[i % 2])
            for k, h in enumerate(hs):
                h["RescaleSlope"] = rng.uniform(0.01, 50.0)
                h["RescaleIntercept"] = rng.uniform(-3000.0, 3000.0)
                if k % 2:
                    h["NumberOfFrames"] = 1
                h["ZzSyntheticNote%d" % k] = rng.random()
                h["ZzFakeVolumeBytes"] = 1
                h["ZzFakeRows"] = 10 ** 9
            self.check_valid(run(hs, BIG), True, req(r, c, n),
                             "opt#%d" % i)

    def test_inputs_not_mutated(self):
        hs = series(3)
        snap = copy.deepcopy(hs)
        allowed = list(ALLOWED)
        subject.pixel_budget(hs, allowed, BIG)
        self.assertEqual(hs, snap, "mut#0")
        self.assertEqual(allowed, list(ALLOWED), "mut#1")


class ExtremesAndBooleans(_Base):
    def test_max_dimensions_no_allocation(self):
        # Shared dict reused 4096 times; the function must only do arithmetic.
        h = hdr(r=8192, c=8192)
        need = req(8192, 8192, 4096)
        self.check_valid(run([h] * 4096, need), True, need, "max#0")
        self.check_valid(run([h] * 4096, need - 1), False, need, "max#1")
        self.check_valid(run([h] * 2, 10 ** 40), True, req(8192, 8192, 2),
                         "max#2")

    def test_slice_count_bounds(self):
        h = hdr(r=1, c=1)
        self.check_valid(run([h] * 2, BIG), True, req(1, 1, 2), "cnt#0")
        self.check_valid(run([h] * 4096, BIG), True, req(1, 1, 4096),
                         "cnt#1")
        for i, n in enumerate((0, 1, 4097)):
            self.check_invalid(run([h] * n, BIG), "cnt#%d" % (i + 2))

    def test_bad_budgets(self):
        for i, b in enumerate((0, -1, True, False, 1.0, float(BIG), "99",
                               None, 10 ** 15 + 0.5)):
            self.check_invalid(run(series(3), b), "bud#%d" % i)

    def test_forged_dimensions_and_bools(self):
        for i, v in enumerate((0, -1, 8193, 2 ** 63, True, False, 2.0,
                               "2", None)):
            for key in ("Rows", "Columns"):
                hs = series(3)
                for h in hs:
                    h[key] = v
                self.check_invalid(run(hs, BIG), "dim%s#%d" % (key[0], i))


def _set(key, val, idx=1):
    def f(hs):
        hs[idx][key] = val
    return f


def _drop(key, idx=1):
    def f(hs):
        del hs[idx][key]
    return f


NEGATIVES = [
    _set("BitsAllocated", 8), _set("BitsAllocated", True),
    _set("BitsStored", 0), _set("BitsStored", 17), _set("BitsStored", True),
    _set("HighBit", 12), _set("HighBit", 10.0),
    _set("SamplesPerPixel", 3), _set("SamplesPerPixel", True),
    _set("PixelRepresentation", 2), _set("PixelRepresentation", True),
    _set("PixelRepresentation", 1),  # non-uniform representation
    _set("PhotometricInterpretation", "MONOCHROME1"),
    _set("RescaleSlope", 0.0), _set("RescaleSlope", -1.0),
    _set("RescaleSlope", float("inf")), _set("RescaleSlope", float("nan")),
    _set("RescaleSlope", True), _set("RescaleSlope", "1"),
    _set("RescaleIntercept", float("-inf")),
    _set("RescaleIntercept", float("nan")),
    _set("RescaleIntercept", True),
    _set("TransferSyntaxUID", "9.9.9.3"), _set("TransferSyntaxUID", None),
    _set("TransferSyntaxUID", "9.9.9.2"),  # allowed but non-uniform
    _set("NumberOfFrames", 2), _set("NumberOfFrames", 0),
    _set("NumberOfFrames", True), _set("NumberOfFrames", 1.0),
    _set("Rows", 3), _set("Columns", 4),  # non-uniform dimensions
    _drop("Rows"), _drop("BitsStored"), _drop("TransferSyntaxUID"),
    _drop("RescaleSlope"),
]


class OneChangeNegatives(_Base):
    def test_control_before_mutation(self):
        self.check_valid(run(series(3), BIG), True, req(2, 3, 3), "neg#ctl")

    def test_each_single_change_is_invalid(self):
        for i, mutate in enumerate(NEGATIVES):
            hs = series(3)
            mutate(hs)
            self.check_invalid(run(hs, BIG), "neg#%d" % i)

    def test_syntax_must_be_explicitly_allowed(self):
        self.check_invalid(run(series(3), BIG, allowed=()), "syn#0")
        self.check_invalid(run(series(3), BIG, allowed=("9.9.9.10",)),
                           "syn#1")
        self.check_valid(run(series(3), BIG, allowed=(SYN,)), True,
                         req(2, 3, 3), "syn#2")

    def test_non_dict_slice(self):
        for i, bad in enumerate((None, [], "x", 7)):
            hs = series(3)
            hs[2] = bad
            self.check_invalid(run(hs, BIG), "nd#%d" % i)