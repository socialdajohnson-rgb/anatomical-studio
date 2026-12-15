"""Synthetic orientation review positions for M1 readiness checks (AS-114).

Interface:
    plane_samples(shape, spacing, limit) -> dict

    shape   -- 3 ints ordered (z, y, x), each in 2..8192. Booleans and floats
               (including 3.0) are rejected.
    spacing -- 3 finite numbers > 0 in mm, matching (z, y, x). Booleans rejected.
    limit   -- int in 3..64. This is the maximum number of indices per plane.

Returns a new dict with keys "axial" (normal z), "coronal" (normal y) and
"sagittal" (normal x). Each value holds:
    axis         -- position of the normal axis within (z, y, x)
    center       -- (n - 1) // 2, which is the lower middle when n is even
    indices      -- sorted unique valid indices along the normal axis. They
                    always contain first (0), last (n - 1) and center. The
                    length is min(limit, n), and the spacing is nearly equal.
    positions_mm -- index * spacing for each index, rounded to 6 decimals
    span_mm      -- (n - 1) * spacing, the centre-to-centre span along the normal
    extent_mm    -- in-plane [rows, cols] extent as voxel count * spacing
The dict also holds "purpose", a fixed note. Results are navigation aids only.
They are never a coverage verdict, an approval, or a clinical statement.

Errors raise PlaneSampleError (a ValueError). Its str() is exactly one fixed
code: E_SHAPE, E_SPACING or E_LIMIT. Raw input is never echoed.
The functions are pure, deterministic and use only stdlib. Memory is
O(limit) and does not depend on shape.
"""
import math
import unittest

MIN_AXIS, MAX_AXIS = 2, 8192
MIN_LIMIT, MAX_LIMIT = 3, 64
PURPOSE = "navigation aid only; not a coverage verdict"
_PLANES = (("axial", 0, (1, 2)), ("coronal", 1, (0, 2)), ("sagittal", 2, (0, 1)))


class PlaneSampleError(ValueError):
    """Validation failure carrying only a fixed code."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _triple(value, code):
    if type(value) not in (list, tuple) or len(value) != 3:
        raise PlaneSampleError(code)
    return tuple(value)


def _validate(shape, spacing, limit):
    dims = _triple(shape, "E_SHAPE")
    for n in dims:
        if type(n) is not int or not MIN_AXIS <= n <= MAX_AXIS:
            raise PlaneSampleError("E_SHAPE")
    sp = []
    for s in _triple(spacing, "E_SPACING"):
        if type(s) not in (int, float):
            raise PlaneSampleError("E_SPACING")
        try:
            f = float(s)
        except OverflowError:
            raise PlaneSampleError("E_SPACING") from None
        if not math.isfinite(f) or f <= 0.0:
            raise PlaneSampleError("E_SPACING")
        sp.append(f)
    if type(limit) is not int or not MIN_LIMIT <= limit <= MAX_LIMIT:
        raise PlaneSampleError("E_LIMIT")
    for n, s in zip(dims, sp):
        if not math.isfinite(n * s):
            raise PlaneSampleError("E_SPACING")
    return dims, tuple(sp), limit


def _axis_indices(n, limit):
    """Return min(limit, n) sorted unique indices in [0, n-1] with 0, n-1, center.

    The grid uses integer round-half-up of j*(n-1)/(k-1). Because k <= n, the
    step is >= 1, so the rounded values strictly increase. j=0 yields 0 and
    j=k-1 yields n-1 exactly. If center is missing, it replaces the interior
    grid point nearest to it (ties go to the lower index). The size stays k.
    """
    k = min(limit, n)
    d = k - 1
    center = (n - 1) // 2
    grid = [(2 * j * (n - 1) + d) // (2 * d) for j in range(k)]
    if center in grid:
        return grid
    drop = min(grid[1:-1], key=lambda i: (abs(i - center), i))
    return sorted([i for i in grid if i != drop] + [center])


def plane_samples(shape, spacing, limit):
    """Return deterministic axial/coronal/sagittal review indices and mm extents."""
    dims, sp, limit = _validate(shape, spacing, limit)
    out = {"purpose": PURPOSE}
    for name, axis, (r, c) in _PLANES:
        n, s = dims[axis], sp[axis]
        idx = _axis_indices(n, limit)
        out[name] = {
            "axis": axis,
            "center": (n - 1) // 2,
            "indices": idx,
            "positions_mm": [round(i * s, 6) for i in idx],
            "span_mm": round((n - 1) * s, 6),
            "extent_mm": [round(dims[r] * sp[r], 6), round(dims[c] * sp[c], 6)],
        }
    return out


class PlaneSamplesTest(unittest.TestCase):
    def test_odd_cube_basic(self):
        r = plane_samples([5, 5, 5], [1.0, 1.0, 1.0], 3)
        for p in ("axial", "coronal", "sagittal"):
            self.assertEqual(r[p]["indices"], [0, 2, 4])
            self.assertEqual(r[p]["center"], 2)
        self.assertEqual(r["purpose"], PURPOSE)

    def test_even_center_lower_middle(self):
        r = plane_samples([4, 6, 8], [1, 1, 1], 3)
        self.assertEqual(r["axial"]["indices"], [0, 1, 3])
        self.assertEqual(r["coronal"]["center"], 2)
        self.assertIn(2, r["coronal"]["indices"])
        self.assertEqual(r["sagittal"]["center"], 3)
        self.assertIn(3, r["sagittal"]["indices"])

    def test_very_short_axes(self):
        r = plane_samples([2, 3, 2], [0.5, 0.5, 0.5], 64)
        self.assertEqual(r["axial"]["indices"], [0, 1])
        self.assertEqual(r["coronal"]["indices"], [0, 1, 2])
        self.assertEqual(r["sagittal"]["positions_mm"], [0.0, 0.5])

    def test_transposed_axes_and_extents(self):
        a = plane_samples([10, 20, 30], [3.0, 2.0, 1.0], 5)
        b = plane_samples([30, 20, 10], [1.0, 2.0, 3.0], 5)
        self.assertEqual(a["axial"]["indices"], b["sagittal"]["indices"])
        self.assertEqual(a["sagittal"]["indices"], b["axial"]["indices"])
        self.assertEqual(a["coronal"]["indices"], b["coronal"]["indices"])
        self.assertEqual(a["axial"]["extent_mm"], [40.0, 30.0])
        self.assertEqual(b["sagittal"]["extent_mm"], [30.0, 40.0])
        self.assertEqual(a["axial"]["span_mm"], 27.0)
        self.assertEqual(a["sagittal"]["span_mm"], b["axial"]["span_mm"])

    def test_boundaries_no_off_by_one(self):
        ns = list(range(2, 130)) + [4095, 4096, 8191, 8192]
        for n in ns:
            for limit in (3, 4, 7, 63, 64):
                idx = _axis_indices(n, limit)
                self.assertEqual(idx[0], 0)
                self.assertEqual(idx[-1], n - 1)
                self.assertEqual(len(idx), min(limit, n))
                self.assertEqual(idx, sorted(set(idx)))
                self.assertTrue(all(0 <= i < n for i in idx))
                self.assertIn((n - 1) // 2, idx)

    def test_full_coverage_when_limit_exceeds_axis(self):
        self.assertEqual(_axis_indices(10, 64), list(range(10)))

    def test_near_equal_spacing(self):
        idx = _axis_indices(8192, 64)
        gaps = [b - a for a, b in zip(idx, idx[1:])]
        self.assertLessEqual(max(gaps), 2 * math.ceil(8191 / 63))
        self.assertGreaterEqual(min(gaps), 1)

    def test_deterministic_and_fresh(self):
        a = plane_samples((7, 8, 9), (1, 2.5, 0.7), 4)
        b = plane_samples((7, 8, 9), (1, 2.5, 0.7), 4)
        self.assertEqual(a, b)
        a["axial"]["indices"].append(99)
        self.assertNotEqual(a, b)

    def _code(self, shape, spacing, limit):
        with self.assertRaises(PlaneSampleError) as cm:
            plane_samples(shape, spacing, limit)
        return str(cm.exception)

    def test_bad_shape(self):
        for s in (None, "abc", {"z": 2}, [2, 2], [2, 2, 2, 2], [1, 5, 5],
                  [8193, 5, 5], [True, 5, 5], [5.0, 5, 5], [5, None, 5], [-3, 5, 5]):
            self.assertEqual(self._code(s, [1, 1, 1], 3), "E_SHAPE")

    def test_bad_spacing(self):
        for s in (None, [1, 1], [0, 1, 1], [-1.0, 1, 1], [float("nan"), 1, 1],
                  [float("inf"), 1, 1], [True, 1, 1], ["1", 1, 1], [10 ** 400, 1, 1],
                  [1e308, 1, 1]):
            self.assertEqual(self._code([5, 5, 5], s, 3), "E_SPACING")

    def test_bad_limit(self):
        for lim in (2, 65, 0, -3, True, 3.0, None, "3", [3]):
            self.assertEqual(self._code([5, 5, 5], [1, 1, 1], lim), "E_LIMIT")

    def test_errors_never_echo_input(self):
        secret = "SYNTH_SECRET_TOKEN"
        for args in (([secret, 5, 5], [1, 1, 1], 3), ([5, 5, 5], [secret, 1, 1], 3),
                     ([5, 5, 5], [1, 1, 1], secret)):
            with self.assertRaises(PlaneSampleError) as cm:
                plane_samples(*args)
            self.assertNotIn(secret, str(cm.exception))
            self.assertNotIn(secret, repr(cm.exception.args))
            self.assertIn(cm.exception.code, ("E_SHAPE", "E_SPACING", "E_LIMIT"))