"""AS-142 integration rehearsal: subject112.order_slices feeding subject114.plane_samples.
Handoff assumptions for PM review (see ADAPTER): globals subject112 and subject114 are injected; order output is a dict with ORDER_KEYS or a 3-tuple;
plane output follows _plane_view; extents are in-plane (row, col) mm in z,y,x order, either n*s or (n-1)*s; PixelSpacing maps to (y, x);
plane_samples may raise ValueError or TypeError.
Unproved: exact error codes, memory bounds, residual definition, anisotropic PixelSpacing acceptance, any coverage or clinical meaning."""
import copy
import math
import random
import unittest

# ---------------- ADAPTER (unspecified schema choices; PM review) ----------------
ORDER_KEYS = ("indices", "median_step", "max_residual")  # ASSUMPTION: dict key names
PLANE_AXES = {"axial": (0, (1, 2)), "coronal": (1, (0, 2)), "sagittal": (2, (0, 1))}  # navigated axis, in-plane axes


def run_order(headers):
    out = subject112.order_slices(headers)  # noqa: F821 (PM-injected global)
    if isinstance(out, dict):
        out = tuple(out[k] for k in ORDER_KEYS)
    idx, step, resid = out
    return list(idx), float(step), float(resid)


def run_planes(shape, spacing, limit):
    return subject114.plane_samples(shape, spacing, limit)  # noqa: F821 (PM-injected global)


def _plane_view(result, plane):
    """ASSUMPTION: either {plane: {'indices', 'extent_mm'}} or {plane: [...], 'extents_mm': {plane: (a, b)}},
    or {'indices': {plane: [...]}, 'extents_mm': {plane: (a, b)}}."""
    entry = result[plane] if plane in result else result["indices"][plane]
    if isinstance(entry, dict):
        return list(entry["indices"]), tuple(entry["extent_mm"])
    return list(entry), tuple(result["extents_mm"][plane])


# ---------------- Synthetic fixtures (independent geometry) ----------------
def _unit(v):
    m = math.sqrt(sum(a * a for a in v))
    return tuple(a / m for a in v)


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


ROW = _unit((1.0, 0.3, -0.2))
_T = (0.1, 1.0, 0.4)
COL = _unit(tuple(t - _dot(_T, ROW) * r for t, r in zip(_T, ROW)))
NORMAL = _cross(ROW, COL)
ORIGIN = (-1234.5, 987.25, 3000.0)
GRID_ROWS, GRID_COLS, PIXEL, STEP = 5, 9, 0.7, 2.5


def make_headers(n=12, step=STEP, sign=1, seed=None):
    heads = [{"ImageOrientationPatient": list(ROW + COL),
              "ImagePositionPatient": [o + sign * k * step * c for o, c in zip(ORIGIN, NORMAL)],
              "PixelSpacing": [PIXEL, PIXEL]} for k in range(n)]
    if seed is not None:
        random.Random(seed).shuffle(heads)
    return heads


def projected(header):
    return _dot(header["ImagePositionPatient"], NORMAL)


def expected_order(heads):
    return sorted(range(len(heads)), key=lambda i: projected(heads[i]))


class OrderingNavigationIntegration(unittest.TestCase):
    def check_indices(self, idx, n, limit):
        self.assertTrue(all(isinstance(i, int) and not isinstance(i, bool) for i in idx))
        self.assertEqual(idx, sorted(set(idx)), "indices must be unique and ascending")
        self.assertEqual((idx[0], idx[-1]), (0, n - 1), "boundary off-by-one")
        self.assertTrue({n // 2, (n - 1) // 2} & set(idx), "center missing")
        self.assertLessEqual(len(idx), limit)
        self.assertGreaterEqual(len(idx), min(3, n))
        if len(idx) >= 3:
            gaps = [b - a for a, b in zip(idx, idx[1:])]
            self.assertLessEqual(max(gaps), 2 * math.ceil((n - 1) / (len(idx) - 1)))

    def check_extent(self, ext, shape, spacing, axes):
        self.assertEqual(len(ext), 2)
        for value, ax in zip(ext, axes):
            options = (shape[ax] * spacing[ax], (shape[ax] - 1) * spacing[ax])
            self.assertTrue(any(math.isclose(value, o, rel_tol=1e-9, abs_tol=1e-9) for o in options),
                            f"extent {value} does not match axis {ax} options {options}")

    def test_tilted_shuffled_order_and_projected_step(self):
        self.assertGreater(abs(abs(NORMAL[2]) - 1.0), 0.05, "fixture must be genuinely tilted")
        for sign in (1, -1):
            with self.subTest(sign=sign):
                heads = make_headers(n=12, sign=sign, seed=1420 + sign)
                before = copy.deepcopy(heads)
                idx, step, resid = run_order(heads)
                self.assertEqual(heads, before, "input must not be mutated")
                self.assertEqual(idx, expected_order(heads))
                proj = [projected(heads[i]) for i in idx]
                diffs = sorted(b - a for a, b in zip(proj, proj[1:]))
                self.assertAlmostEqual(diffs[len(diffs) // 2], STEP, places=6)  # independent derivation
                self.assertAlmostEqual(step, STEP, places=6)
                self.assertNotAlmostEqual(step, abs(NORMAL[2]) * STEP, places=3)  # not raw z delta
                self.assertGreaterEqual(resid, 0.0)
                self.assertLess(resid, 0.05)

    def test_axial_navigation_maps_to_ordered_sources(self):
        for n in (16, 17):  # even versus odd center
            with self.subTest(n=n):
                heads = make_headers(n=n, seed=142 + n)
                idx, step, _ = run_order(heads)
                shape, spacing = (len(idx), GRID_ROWS, GRID_COLS), (step, PIXEL, PIXEL)
                axial, ext = _plane_view(run_planes(shape, spacing, 6), "axial")
                self.check_indices(axial, n, 6)
                base = min(projected(h) for h in heads)
                for a in axial:
                    self.assertAlmostEqual(projected(heads[idx[a]]) - base, a * STEP, places=6)
                self.assertEqual(idx[axial[0]], expected_order(heads)[0])
                self.assertEqual(idx[axial[-1]], expected_order(heads)[-1])
                self.check_extent(ext, shape, spacing, PLANE_AXES["axial"][1])

    def test_physical_extents_use_non_square_axes(self):
        configs = (((7, 11, 13), (2.5, 0.6, 0.9)), ((13, 7, 11), (0.9, 2.5, 0.6)))  # transposed
        for shape, spacing in configs:
            with self.subTest(shape=shape):
                first = run_planes(shape, spacing, 4)
                self.assertEqual(first, run_planes(shape, spacing, 4), "must be deterministic")
                for plane, (nav, inplane) in PLANE_AXES.items():
                    idx, ext = _plane_view(first, plane)
                    self.check_indices(idx, shape[nav], 4)
                    self.check_extent(ext, shape, spacing, inplane)

    def test_short_stack_and_large_axis_boundaries(self):
        heads = make_headers(n=3, seed=7)
        idx, step, _ = run_order(heads)
        self.assertEqual(idx, expected_order(heads))
        shape = (3, 2, 8192)
        res = run_planes(shape, (step, PIXEL, PIXEL), 64)
        self.assertEqual(_plane_view(res, "axial")[0], [0, 1, 2])
        self.assertEqual(_plane_view(res, "coronal")[0], [0, 1])
        self.check_indices(_plane_view(res, "sagittal")[0], 8192, 64)
        big = run_planes((8192, 8192, 8192), (1.0, 1.0, 1.0), 64)  # would exhaust memory if dense
        for plane in PLANE_AXES:
            self.check_indices(_plane_view(big, plane)[0], 8192, 64)

    def test_order_slices_rejects_invalid_stacks(self):
        def gap():
            h = make_headers(10)
            del h[4]
            return h

        def mutate(fn, n=8):
            h = make_headers(n)
            fn(h)
            return h

        cases = {
            "gap": gap(),
            "duplicate": mutate(lambda h: h.append(copy.deepcopy(h[3]))),
            "too_few": make_headers(2),
            "bool_coordinate": mutate(lambda h: h[1]["ImagePositionPatient"].__setitem__(0, True)),
            "nan_coordinate": mutate(lambda h: h[2]["ImagePositionPatient"].__setitem__(1, math.nan)),
            "inplane_drift": mutate(lambda h: h[5].__setitem__("ImagePositionPatient",
                                    [p + 0.8 * r for p, r in zip(h[5]["ImagePositionPatient"], ROW)])),
            "inconsistent_orientation": mutate(lambda h: h[2].__setitem__("ImageOrientationPatient", list(COL + ROW))),
            "non_orthonormal": mutate(lambda h: [x.__setitem__("ImageOrientationPatient",
                                      [v * 1.01 for v in ROW] + list(COL)) for x in h]),
            "spacing_mismatch": mutate(lambda h: h[0].__setitem__("PixelSpacing", [0.8, 0.8])),
            "zero_spacing": mutate(lambda h: [x.__setitem__("PixelSpacing", [0.0, 0.0]) for x in h]),
        }
        for name, heads in cases.items():
            with self.subTest(case=name):
                with self.assertRaises(ValueError):
                    run_order(heads)

    def test_plane_samples_rejects_invalid_inputs(self):
        good_shape, good_spacing = (4, 5, 6), (1.0, 0.5, 0.5)
        cases = [
            ((1, 5, 6), good_spacing, 3), ((4, 5, 8193), good_spacing, 3), ((4, 5), good_spacing, 3),
            ((4, True, 6), good_spacing, 3), (good_shape, (0.0, 0.5, 0.5), 3), (good_shape, (1.0, -0.5, 0.5), 3),
            (good_shape, (1.0, 0.5, math.inf), 3), (good_shape, (math.nan, 0.5, 0.5), 3),
            (good_shape, (True, 0.5, 0.5), 3), (good_shape, (1.0, 0.5), 3),
            (good_shape, good_spacing, 2), (good_shape, good_spacing, 65), (good_shape, good_spacing, True),
        ]
        for shape, spacing, limit in cases:
            with self.subTest(shape=shape, spacing=spacing, limit=limit):
                with self.assertRaises((ValueError, TypeError)):
                    run_planes(shape, spacing, limit)