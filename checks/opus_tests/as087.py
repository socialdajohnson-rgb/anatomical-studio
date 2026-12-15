"""AS-087 rehearsal: subject19 affine/scene round trip feeding subject23 comparison.
Handoff assumptions: PM injects globals subject19 (make_affine, to_scene, from_scene)
and subject23 (compare_geometry); scene axes equal RAS metres; common frame is LPS mm;
the oracle below derives LPS independently from DICOM conventions.
Unproved: rejection exception types (ValueError or TypeError accepted), reason codes,
whether reflection or left-right refusal raises or returns passed False (spec gap, both
accepted), the exact inclusive 0.5 mm edge under floating point, overflow paths."""

import copy
import itertools
import json
import math
import unittest

ORIENT = (0.6, 0.8, 0.0, 0.0, 0.0, -1.0)  # oblique column dir, row dir
ORIGIN = (-12.5, 30.25, 7.0)
SPACING = (0.7, 1.3)  # PixelSpacing: row spacing, column spacing (anisotropic)
STEP = 2.5
LANDMARK_IDX = {"left": (10, 20, 3), "right": (40, 5, 1),
                "top": (22, 8, 9), "front": (5, 33, 6)}  # noncoplanar, asymmetric
BOUND_IDX = {"kidney_left": ((8, 10, 2), (14, 26, 5)),
             "kidney_right": ((30, 9, 1), (38, 22, 4)),
             "spleen": ((20, 3, 6), (29, 12, 9))}
RESULT_KEYS = {"passed", "max_landmark_mm", "max_face_mm", "reason"}
REJECT = (ValueError, TypeError)


def _subject(n):
    obj = globals().get("subject%02d" % n)
    if obj is None:
        raise AssertionError("PM must inject global subject%02d" % n)
    return obj


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def oracle_lps(idx, origin=ORIGIN, spacing=SPACING):
    """Independent DICOM oracle: column uses spacing[1], row uses spacing[0]."""
    c, r = ORIENT[:3], ORIENT[3:]
    n = _cross(c, r)
    i, j, k = idx
    return [origin[a] + i * spacing[1] * c[a] + j * spacing[0] * r[a] + k * STEP * n[a]
            for a in range(3)]


def scene_to_mm(xyz, scale=1000.0, mirror=False):
    """Scene RAS metres back to common LPS mm; mutations: wrong scale, missed x sign."""
    x, y, z = (v * scale for v in xyz)
    return [x if mirror else -x, -y, z]


def build_geometry(lps_of):
    points = {name: list(lps_of(idx)) for name, idx in LANDMARK_IDX.items()}
    bounds = {}
    for name, (lo, hi) in BOUND_IDX.items():
        corners = [lps_of(c) for c in itertools.product(*zip(lo, hi))]
        box = []
        for a in range(3):
            vals = [p[a] for p in corners]
            box += [min(vals), max(vals)]
        bounds[name] = box
    return {"points": points, "bounds": bounds}


def apply_affine(aff, idx):
    v = list(idx) + [1.0]
    return [sum(aff[r][c] * v[c] for c in range(4)) for r in range(3)]


class AffineToSceneComparison(unittest.TestCase):

    def setUp(self):
        self.s19 = _subject(19)
        self.s23 = _subject(23)
        self.reference = build_geometry(oracle_lps)

    def _affine(self, origin=ORIGIN, spacing=SPACING):
        return self.s19.make_affine(list(ORIENT), list(origin), list(spacing), STEP)

    def _candidate(self, aff, **mutation):
        to_scene = self.s19.to_scene
        return build_geometry(
            lambda idx: scene_to_mm(to_scene(aff, [float(v) for v in idx]), **mutation))

    def _compare(self, candidate):
        out = self.s23.compare_geometry(copy.deepcopy(self.reference), candidate)
        self.assertEqual(set(out), RESULT_KEYS)
        json.dumps(out, allow_nan=False)
        return out

    def _assert_refused(self, candidate):
        try:
            out = self._compare(candidate)
        except ValueError:
            return
        self.assertIs(out["passed"], False)

    def test_correct_round_trip_matches_independent_oracle(self):
        aff = self._affine()
        self.assertEqual(len(aff), 4)
        self.assertTrue(all(len(row) == 4 for row in aff))
        for a, b in zip(aff[3], (0.0, 0.0, 0.0, 1.0)):
            self.assertAlmostEqual(a, b, places=12)
        for name, idx in LANDMARK_IDX.items():
            expect = oracle_lps(idx)
            for got, want in zip(apply_affine(aff, idx), expect):
                self.assertAlmostEqual(got, want, places=9, msg=name)
            scene = self.s19.to_scene(aff, [float(v) for v in idx])
            want_scene = [-expect[0] / 1000.0, -expect[1] / 1000.0, expect[2] / 1000.0]
            for got, want in zip(scene, want_scene):
                self.assertAlmostEqual(got, want, places=12, msg=name)
            back = self.s19.from_scene(aff, scene)
            for got, want in zip(back, idx):
                self.assertAlmostEqual(got, want, places=9, msg=name)
        out = self._compare(self._candidate(aff))
        self.assertIs(out["passed"], True)
        self.assertLess(out["max_landmark_mm"], 1e-6)
        self.assertLess(out["max_face_mm"], 1e-6)

    def test_mirrored_scene_and_label_reversal_are_refused(self):
        aff = self._affine()
        self._assert_refused(self._candidate(aff, mirror=True))
        swapped = self._candidate(aff)
        pts = swapped["points"]
        pts["left"], pts["right"] = pts["right"], pts["left"]
        self._assert_refused(swapped)

    def test_metre_vs_mm_confusion_is_refused(self):
        self._assert_refused(self._candidate(self._affine(), scale=1.0))

    def test_swapped_row_column_spacing_hidden_by_self_inverse_but_caught(self):
        bad = self._affine(spacing=SPACING[::-1])
        for idx in LANDMARK_IDX.values():
            scene = self.s19.to_scene(bad, [float(v) for v in idx])
            for got, want in zip(self.s19.from_scene(bad, scene), idx):
                self.assertAlmostEqual(got, want, places=9)  # shared inverse agrees
        out = self._compare(self._candidate(bad))
        self.assertIs(out["passed"], False)
        self.assertGreater(out["max_landmark_mm"], 0.5)
        self.assertGreater(out["max_face_mm"], 0.5)

    def test_shifted_origin_tolerance_edges(self):
        near = (ORIGIN[0] + 0.3, ORIGIN[1], ORIGIN[2])
        out = self._compare(self._candidate(self._affine(origin=near)))
        self.assertIs(out["passed"], True)
        self.assertAlmostEqual(out["max_landmark_mm"], 0.3, places=6)
        self.assertAlmostEqual(out["max_face_mm"], 0.3, places=6)
        far = (ORIGIN[0], ORIGIN[1] - 0.8, ORIGIN[2])
        out = self._compare(self._candidate(self._affine(origin=far)))
        self.assertIs(out["passed"], False)
        self.assertAlmostEqual(out["max_landmark_mm"], 0.8, places=6)

    def test_invalid_affine_inputs_and_reflected_bases_rejected(self):
        mk = self.s19.make_affine
        bad_calls = [
            ([0.6, 0.8, 0.0, 0.1, 0.0, -1.0], ORIGIN, SPACING, STEP),  # nonorthonormal
            (ORIENT, [math.nan, 0.0, 0.0], SPACING, STEP),
            (ORIENT, [0.0, 0.0], SPACING, STEP),
            (ORIENT, ORIGIN, [0.0, 1.3], STEP),
            (ORIENT, ORIGIN, [0.7, -1.3], STEP),
            (ORIENT, ORIGIN, [True, 1.3], STEP),
            (ORIENT, ORIGIN, SPACING, math.inf),
        ]
        for orient, origin, spacing, step in bad_calls:
            with self.subTest(orient=orient, origin=origin, spacing=spacing, step=step):
                with self.assertRaises(REJECT):
                    mk(list(orient), list(origin), list(spacing), step)
        good = self._affine()
        reflected = copy.deepcopy(good)
        degenerate = copy.deepcopy(good)
        for r in range(3):
            reflected[r][2] = -reflected[r][2]
            degenerate[r][2] = 0.0
        scene = self.s19.to_scene(good, [10.0, 20.0, 3.0])
        for aff in (reflected, degenerate):
            with self.assertRaises(REJECT):
                self.s19.to_scene(aff, [10.0, 20.0, 3.0])
            with self.assertRaises(REJECT):
                self.s19.from_scene(aff, scene)