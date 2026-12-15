"""AS-086 integration rehearsal: oblique phantom landmarks (subject29 -> subject19).

Assumptions: subject29.make_case yields a single CT series with shared orientation and
spacing; positions and spacing are in mm; ImageOrientationPatient is (column dir, row dir);
subject19 maps (column, row, slice) to LPS mm and to_scene returns RAS metres.
Unproved: which exception types signal rejection (contracts name none); how the "shift"
fault moves a slice (detection assumes a single displaced origin, not a whole-series
translation); that "reflected" rejection lives in to_scene/from_scene rather than make_affine.
"""
import copy
import math
import random
import unittest

TOL_MM = 1e-6
TOL_M = 1e-9
REJECT = (ValueError, TypeError, ArithmeticError)


class GeometryFault(Exception):
    """Raised by the rehearsal's independent geometry derivation."""


def _subject(name):
    obj = globals().get(name)
    if obj is None:
        raise AssertionError(f"PM must inject global {name}")
    return obj


def _sub(a, b): return [x - y for x, y in zip(a, b)]
def _add(a, b): return [x + y for x, y in zip(a, b)]
def _scale(a, k): return [x * k for x in a]
def _dot(a, b): return sum(x * y for x, y in zip(a, b))
def _norm(a): return math.sqrt(_dot(a, a))


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _derive(headers):
    """Independent sort/step derivation; refuses any displaced or inconsistent slice."""
    first = headers[0]
    orient = [float(v) for v in first["ImageOrientationPatient"]]
    spacing = [float(v) for v in first["PixelSpacing"]]
    for h in headers:
        if [float(v) for v in h["ImageOrientationPatient"]] != orient:
            raise GeometryFault("mixed orientation")
        if [float(v) for v in h["PixelSpacing"]] != spacing:
            raise GeometryFault("mixed spacing")
    f, g = orient[:3], orient[3:]
    n = _cross(f, g)
    n = _scale(n, 1.0 / _norm(n))
    ordered = sorted(headers, key=lambda h: _dot(h["ImagePositionPatient"], n))
    proj = [_dot(h["ImagePositionPatient"], n) for h in ordered]
    steps = [b - a for a, b in zip(proj, proj[1:])]
    if not steps or min(steps) <= TOL_MM:
        raise GeometryFault("non-positive projected step")
    step = (proj[-1] - proj[0]) / (len(proj) - 1)
    origin = [float(v) for v in ordered[0]["ImagePositionPatient"]]
    for k, h in enumerate(ordered):
        predicted = _add(origin, _scale(n, k * step))
        if _norm(_sub(h["ImagePositionPatient"], predicted)) > TOL_MM:
            raise GeometryFault(f"displaced origin at sorted slice {k}")
    return {"orient": orient, "f": f, "g": g, "n": n, "spacing": spacing,
            "step": step, "origin": origin, "ordered": ordered}


def _landmarks(rows, cols, count):
    return [(0.5, 0.25, 0.0), (cols - 1.5, rows * 0.4 + 0.3, 3.5),
            (cols * 0.33 + 0.1, rows - 1.25, count - 4.25), (1.7, 2.9, count - 1.5)]


def _expected_ras_m(geo, index3):
    """Built from actual slice positions and true spacing, not from the affine."""
    c, r, s = index3
    pos = [h["ImagePositionPatient"] for h in geo["ordered"]]
    lo = min(int(math.floor(s)), len(pos) - 1)
    hi = min(lo + 1, len(pos) - 1)
    base = _add(pos[lo], _scale(_sub(pos[hi], pos[lo]), s - lo))
    row_sp, col_sp = geo["spacing"]
    lps = _add(base, _add(_scale(geo["f"], c * col_sp), _scale(geo["g"], r * row_sp)))
    return [-lps[0] / 1000.0, -lps[1] / 1000.0, lps[2] / 1000.0]


def _build(geo):
    return _subject("subject19").make_affine(
        copy.deepcopy(geo["orient"]), copy.deepcopy(geo["origin"]),
        copy.deepcopy(geo["spacing"]), geo["step"])


class ObliquePhantomLandmarks(unittest.TestCase):
    def setUp(self):
        self.s29 = _subject("subject29")
        self.s19 = _subject("subject19")
        self.assertTrue(callable(self.s29.make_case))
        for fn in ("make_affine", "to_scene", "from_scene"):
            self.assertTrue(callable(getattr(self.s19, fn)))

    def _valid(self, seed):
        case = copy.deepcopy(self.s29.make_case(seed=seed))
        self.assertIs(case["expected_pass"], True)
        self.assertEqual(case["plan"]["count"], len(case["headers"]))
        return case

    def _assert_close(self, got, want, tol, msg):
        self.assertEqual(len(got), 3, msg)
        for a, b in zip(got, want):
            self.assertTrue(math.isfinite(a), msg)
            self.assertAlmostEqual(a, b, delta=tol, msg=msg)

    def test_landmarks_and_slice_positions_in_metres(self):
        for seed in (1, 7):
            with self.subTest(seed=seed):
                case = self._valid(seed)
                geo = _derive(case["headers"])
                self.assertGreater(geo["step"], 0.0)
                affine = _build(geo)
                self.assertEqual(len(affine), 4)
                self._assert_close(affine[3][:3], [0.0, 0.0, 0.0], 0.0, "bottom row")
                self.assertEqual(affine[3][3], 1)
                self._assert_close([affine[i][3] for i in range(3)], geo["origin"],
                                   TOL_MM, "true origin in mm")
                h0 = case["headers"][0]
                for lm in _landmarks(h0["Rows"], h0["Columns"], len(case["headers"])):
                    self.assertTrue(any(v != int(v) for v in lm), "landmark must be unsnapped")
                    got = self.s19.to_scene(copy.deepcopy(affine), list(lm))
                    self._assert_close(got, _expected_ras_m(geo, lm), TOL_M, f"landmark {lm}")
                for k, h in enumerate(geo["ordered"]):
                    p = h["ImagePositionPatient"]
                    want = [-p[0] / 1000.0, -p[1] / 1000.0, p[2] / 1000.0]
                    got = self.s19.to_scene(copy.deepcopy(affine), [0, 0, k])
                    self._assert_close(got, want, TOL_M, f"actual slice {k}")

    def test_reversed_input_order_gives_same_geometry(self):
        state = random.getstate()
        case = self._valid(1)
        self.assertEqual(case, copy.deepcopy(self.s29.make_case(seed=1)), "reproducible")
        self.assertEqual(random.getstate(), state, "global RNG untouched")
        fwd = _derive(case["headers"])
        rev = _derive(list(reversed(copy.deepcopy(case["headers"]))))
        self.assertEqual([h["SOPInstanceUID"] for h in fwd["ordered"]],
                         [h["SOPInstanceUID"] for h in rev["ordered"]])
        a_fwd, a_rev = _build(fwd), _build(rev)
        for i in range(4):
            for j in range(4):
                self.assertAlmostEqual(a_fwd[i][j], a_rev[i][j], delta=TOL_MM)
        h0 = case["headers"][0]
        for lm in _landmarks(h0["Rows"], h0["Columns"], len(case["headers"])):
            self._assert_close(self.s19.to_scene(a_rev, list(lm)),
                               _expected_ras_m(fwd, lm), TOL_M, f"reversed {lm}")

    def test_from_scene_recovers_unsnapped_indices(self):
        case = self._valid(3)
        geo = _derive(case["headers"])
        affine = _build(geo)
        h0 = case["headers"][0]
        for lm in _landmarks(h0["Rows"], h0["Columns"], len(case["headers"])):
            back = self.s19.from_scene(copy.deepcopy(affine), _expected_ras_m(geo, lm))
            self._assert_close(back, list(lm), 1e-6, f"inverse {lm}")

    def test_shift_fault_is_never_a_clean_series(self):
        case = copy.deepcopy(self.s29.make_case(fault="shift", seed=1))
        self.assertIs(case["expected_pass"], False)
        with self.assertRaises(GeometryFault):
            _derive(case["headers"])
        # A naive pipeline trusting the first origin and median step must still disagree
        # with at least one actual slice position; that disagreement may not be dropped.
        h0 = case["headers"][0]
        f, g = h0["ImageOrientationPatient"][:3], h0["ImageOrientationPatient"][3:]
        n = _cross(f, g)
        n = _scale(n, 1.0 / _norm(n))
        ordered = sorted(case["headers"], key=lambda h: _dot(h["ImagePositionPatient"], n))
        proj = [_dot(h["ImagePositionPatient"], n) for h in ordered]
        step = sorted(b - a for a, b in zip(proj, proj[1:]))[len(proj) // 2 - 1]
        origin = ordered[0]["ImagePositionPatient"]
        worst = max(_norm(_sub(h["ImagePositionPatient"], _add(origin, _scale(n, k * step))))
                    for k, h in enumerate(ordered))
        self.assertGreater(worst, TOL_MM, "displaced origin must remain visible")

    def test_inconsistent_spacing_and_mixed_frame_refused(self):
        bad = copy.deepcopy(self.s29.make_case(fault="inconsistent_spacing", seed=2))
        self.assertIs(bad["expected_pass"], False)
        with self.assertRaises(GeometryFault):
            _derive(bad["headers"])
        mixed = copy.deepcopy(self.s29.make_case(fault="mixed_frame", seed=2))
        self.assertIs(mixed["expected_pass"], False)
        frames = {h["FrameOfReferenceUID"] for h in mixed["headers"]}
        self.assertGreater(len(frames), 1, "geometry contract cannot express frame checks")

    def test_coordinate_boundary_rejections(self):
        geo = _derive(self._valid(1)["headers"])
        o, p, sp, st = geo["orient"], geo["origin"], geo["spacing"], geo["step"]
        bad_inputs = {
            "nonorthonormal": ([1, 0, 0, 0, 0.9, 0], p, sp, st),
            "short_orient": (o[:5], p, sp, st),
            "nan_origin": (o, [float("nan"), 0, 0], sp, st),
            "bool_spacing": (o, p, [True, sp[1]], st),
            "zero_spacing": (o, p, [0.0, sp[1]], st),
            "zero_step": (o, p, sp, 0.0),
            "negative_step": (o, p, sp, -st),
        }
        for label, args in bad_inputs.items():
            with self.subTest(label=label), self.assertRaises(REJECT):
                self.s19.make_affine(*copy.deepcopy(args))
        affine = _build(geo)
        degenerate = copy.deepcopy(affine)
        for i in range(3):
            degenerate[i][2] = 0.0
        with self.assertRaises(REJECT):
            self.s19.from_scene(degenerate, [0.0, 0.0, 0.0])
        reflected = copy.deepcopy(affine)
        for i in range(3):
            reflected[i][2] = -reflected[i][2]
        with self.assertRaises(REJECT):
            self.s19.to_scene(reflected, [1.5, 2.5, 3.5])