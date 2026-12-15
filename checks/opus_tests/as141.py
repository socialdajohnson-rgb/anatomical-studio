"""AS-141 integration rehearsal: subject29.make_case feeding subject112.order_slices.
Assumptions: the PM injects globals subject29 and subject112. order_slices returns
a 3-tuple or a dict resolved by Adapter. Invalid geometry raises ValueError; the
codes themselves are not checked. An independent oracle decides whether each
fault alters geometry.
Unproved: exact error codes, the residual definition, whether make_case geometry
is seed-fixed, rejection of mixed FrameOfReferenceUID, duplicate-UID detection
(outside the order_slices contract), and behaviour at threshold edges or 4096 slices.
"""
import copy
import math
import random
import unittest


class Adapter:
    """Schema choices pending PM review; no behaviour is substituted here."""
    RESULT_KEYS = (("indices", "order"), ("median_step", "step"),
                   ("max_residual", "residual"))
    INVALID = (ValueError,)            # fixed codes unspecified: type only
    BAD_ARGUMENT = (ValueError, TypeError)  # make_case validation type unspecified
    GEOMETRY_SEED_FIXED = None         # True if seed may only shuffle, never move slices
    RESIDUAL_BOUND_MM = 0.5            # residual units/definition unspecified
    FAULTS = ("missing", "duplicate", "mixed_frame", "scout", "shift",
              "inconsistent_spacing", "unknown_age", "zero_scale", "multiframe")

    @staticmethod
    def case(fault=None, seed=1):
        return subject29.make_case(fault=fault, seed=seed)  # noqa: F821 (PM global)

    @classmethod
    def order(cls, headers):
        r = subject112.order_slices(headers)  # noqa: F821 (PM global)
        if isinstance(r, dict):
            vals = []
            for names in cls.RESULT_KEYS:
                key = next((n for n in names if n in r), None)
                if key is None:
                    raise AssertionError("unmapped result keys %r" % sorted(r))
                vals.append(r[key])
        else:
            vals = list(r)
            if len(vals) != 3:
                raise AssertionError("unexpected result shape %r" % (r,))
        return list(vals[0]), float(vals[1]), float(vals[2])


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0]]


def _median(v):
    s = sorted(v)
    m = len(s) // 2
    return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2.0


def oracle(headers):
    """Independent expectation from the AS-112 text: None if invalid, else geometry."""
    try:
        if not 3 <= len(headers) <= 4096:
            return None
        o0, s0 = headers[0]["ImageOrientationPatient"], headers[0]["PixelSpacing"]
        pos = []
        for h in headers:
            o, p, s = (h["ImageOrientationPatient"], h["ImagePositionPatient"],
                       h["PixelSpacing"])
            if len(o) != 6 or len(p) != 3 or len(s) != 2:
                return None
            if not all(_num(v) for v in [*o, *p, *s]) or min(s) <= 0:
                return None
            if any(abs(a - b) > 1e-6 for a, b in zip(o, o0)):
                return None
            if any(abs(a - b) > 1e-9 for a, b in zip(s, s0)):
                return None
            pos.append([float(v) for v in p])
    except (KeyError, TypeError, IndexError):
        return None
    r, c = list(o0[:3]), list(o0[3:])
    if (abs(_dot(r, r) - 1) > 1e-6 or abs(_dot(c, c) - 1) > 1e-6
            or abs(_dot(r, c)) > 1e-6):
        return None
    n = _cross(r, c)
    length = math.sqrt(_dot(n, n))
    n = [v / length for v in n]
    z = [_dot(p, n) for p in pos]
    order = sorted(range(len(z)), key=z.__getitem__)
    zs = [z[i] for i in order]
    d = [b - a for a, b in zip(zs, zs[1:])]
    if min(d) <= 0.01:
        return None
    med = _median(d)
    if any(abs(x - med) > max(0.05, 0.01 * med) for x in d):
        return None
    base = [pos[order[0]][k] - zs[0] * n[k] for k in range(3)]
    for i in order:
        drift = [pos[i][k] - z[i] * n[k] - base[k] for k in range(3)]
        if math.sqrt(_dot(drift, drift)) > 0.5:
            return None
    return {"order": order, "z": zs, "median": med, "normal": n}


def _uids(headers):
    return [h["SOPInstanceUID"] for h in headers]


class SliceOrderIntegration(unittest.TestCase):
    def setUp(self):
        self.case = Adapter.case()
        self.headers = copy.deepcopy(self.case["headers"])
        self.geo = oracle(self.headers)

    def assertPhysicalOrder(self, headers, idx):
        self.assertEqual(sorted(idx), list(range(len(headers))))
        got = [h["ImagePositionPatient"] for h in (headers[i] for i in idx)]
        want = [self.headers[i]["ImagePositionPatient"] for i in self.geo["order"]]
        for g, w in zip(got, want):
            for a, b in zip(g, w):
                self.assertAlmostEqual(a, b, places=9)

    def test_tilted_case_projected_monotonic_order(self):
        self.assertTrue(self.case["expected_pass"])
        self.assertEqual(self.case["plan"]["count"], len(self.headers))
        self.assertIsNotNone(self.geo, "valid synthetic case fails AS-112 rules")
        self.assertGreaterEqual(sum(abs(v) > 1e-3 for v in self.geo["normal"]), 2)
        before = copy.deepcopy(self.headers)
        idx, step, res = Adapter.order(self.headers)
        self.assertEqual(self.headers, before, "order_slices mutated its input")
        self.assertEqual(idx, self.geo["order"])
        zs = [_dot(self.headers[i]["ImagePositionPatient"], self.geo["normal"])
              for i in idx]
        self.assertTrue(all(b - a > 0.01 for a, b in zip(zs, zs[1:])))
        self.assertAlmostEqual(step, self.geo["median"], places=6)
        self.assertTrue(0.0 <= res <= Adapter.RESIDUAL_BOUND_MM)

    def test_reversal_and_shuffle_invariance(self):
        ordered = [self.headers[i] for i in self.geo["order"]]
        idx, _, _ = Adapter.order(list(reversed(ordered)))
        self.assertEqual(idx, list(range(len(ordered) - 1, -1, -1)))
        ref = [_uids(self.headers)[i] for i in self.geo["order"]]
        for k in range(5):
            perm = list(range(len(self.headers)))
            random.Random(1000 + k).shuffle(perm)
            shuffled = [copy.deepcopy(self.headers[j]) for j in perm]
            idx, _, _ = Adapter.order(shuffled)
            self.assertPhysicalOrder(shuffled, idx)
            self.assertEqual([shuffled[i]["SOPInstanceUID"] for i in idx], ref)

    def test_seed_reproducibility_and_ordered_geometry(self):
        state = random.getstate()
        self.assertEqual(Adapter.case(seed=3), Adapter.case(seed=3))
        for bad in ("bogus", 7):
            with self.assertRaises(Adapter.BAD_ARGUMENT):
                Adapter.case(fault=bad)
        geos = []
        for seed in (1, 2, 3):
            hs = Adapter.case(seed=seed)["headers"]
            geo = oracle(hs)
            self.assertIsNotNone(geo)
            self.assertEqual(Adapter.order(hs)[0], geo["order"])
            geos.append([hs[i]["ImagePositionPatient"] for i in geo["order"]])
        self.assertEqual(random.getstate(), state, "global RNG touched")
        if Adapter.GEOMETRY_SEED_FIXED is None:
            self.skipTest("spec gap: seed-fixed geometry unspecified; cross-seed equality unchecked")
        same = all(math.isclose(a, b, abs_tol=1e-9) for g in geos[1:]
                   for p, q in zip(geos[0], g) for a, b in zip(p, q))
        self.assertEqual(same, Adapter.GEOMETRY_SEED_FIXED)

    def test_duplicate_position_distinct_uid_rejected(self):
        extra = copy.deepcopy(self.headers[0])
        extra["SOPInstanceUID"] = extra["SOPInstanceUID"] + ".999"
        extra["ImagePositionPatient"] = [p + 0.004 * n for p, n in
                                         zip(extra["ImagePositionPatient"], self.geo["normal"])]
        hs = self.headers[:5] + [extra] + self.headers[5:]
        self.assertEqual(len(set(_uids(hs))), len(hs))
        self.assertIsNone(oracle(hs))
        with self.assertRaises(Adapter.INVALID):
            Adapter.order(hs)

    def test_duplicate_uid_distinct_position_is_outside_contract(self):
        # order_slices sees no UIDs; uniqueness must be enforced elsewhere (unproved).
        self.headers[1]["SOPInstanceUID"] = self.headers[0]["SOPInstanceUID"]
        self.assertEqual(len(set(_uids(self.headers))), len(self.headers) - 1)
        self.assertEqual(Adapter.order(self.headers)[0], self.geo["order"])

    def test_each_fault_matches_independent_geometry_verdict(self):
        for fault in Adapter.FAULTS:
            with self.subTest(fault=fault):
                case = Adapter.case(fault=fault)
                self.assertFalse(case["expected_pass"])
                self.assertNotEqual(case["headers"], self.case["headers"])
                hs = copy.deepcopy(case["headers"])
                geo = oracle(hs)
                if fault == "duplicate":
                    self.assertTrue(geo is None or len(set(_uids(hs))) < len(hs))
                if geo is None:
                    with self.assertRaises(Adapter.INVALID):
                        Adapter.order(hs)
                else:
                    self.assertEqual(Adapter.order(hs)[0], geo["order"])

    def test_finite_and_type_guards(self):
        for key, value in (("ImagePositionPatient", [float("nan"), 0.0, 0.0]),
                           ("ImagePositionPatient", [True, 0.0, 0.0]),
                           ("PixelSpacing", [0.0, 0.5])):
            with self.subTest(key=key, value=value):
                hs = copy.deepcopy(self.headers)
                hs[2][key] = value
                self.assertIsNone(oracle(hs))
                with self.assertRaises(Adapter.INVALID):
                    Adapter.order(hs)