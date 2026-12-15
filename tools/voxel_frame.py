"""Pure-stdlib DICOM-style voxel/scene coordinate conversion (AS-102, corrects AS-019).

make_affine(orientation, origin, pixel_spacing, step) returns a 4x4 list of rows
mapping homogeneous (column, row, slice, 1) to LPS millimetres:
  * orientation[0:3] (u) is the direction of increasing column,
    orientation[3:6] (v) is the direction of increasing row;
  * pixel_spacing is (row spacing, column spacing): column steps scale u by
    pixel_spacing[1], row steps scale v by pixel_spacing[0];
  * slice steps move `step` mm (> 0) along normalize(u x v).
Each axis length must satisfy |len - 1| <= 1e-6 and |u . v| <= 1e-6 (both
inclusive, independent checks). u and v are used as given; only the cross
product is normalized, so its pre-normalization length is never a rejection
criterion. to_scene converts LPS mm to RAS metres via (-x, -y, z) / 1000;
from_scene inverts the full 3x3 linear part by Cramer's rule, so it undoes any
accepted (not necessarily exactly orthonormal) map. Degenerate, reflected or
nonfinite bases, results and inputs raise CoordinateError. Bools, non-real
values and wrong shapes are rejected. No anatomy is inferred and no axis is
ever flipped automatically. Scene axes are assumed to coincide with RAS.
"""
import math
import unittest

TOL = 1e-6
_DEGEN = 1e-12


class CoordinateError(ValueError):
    """Raised for any rejected input, basis or result."""


def _num(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CoordinateError(f"{name} must be a real number")
    try:
        f = float(value)
    except OverflowError:
        raise CoordinateError(f"{name} is out of range") from None
    if not math.isfinite(f):
        raise CoordinateError(f"{name} must be finite")
    return f


def _vec(seq, n, name):
    if not isinstance(seq, (list, tuple)) or len(seq) != n:
        raise CoordinateError(f"{name} must be a list or tuple of length {n}")
    return [_num(v, f"{name}[{i}]") for i, v in enumerate(seq)]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _det3(m):
    return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
            - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))


def _require_finite(values, what):
    if not all(math.isfinite(v) for v in values):
        raise CoordinateError(f"nonfinite {what}")


def _check_affine(affine):
    if not isinstance(affine, (list, tuple)) or len(affine) != 4:
        raise CoordinateError("affine must be 4 rows")
    rows = [_vec(r, 4, f"affine[{i}]") for i, r in enumerate(affine)]
    if rows[3] != [0.0, 0.0, 0.0, 1.0]:
        raise CoordinateError("affine bottom row must be [0, 0, 0, 1]")
    m = [r[:3] for r in rows[:3]]
    scale = 1.0
    for j in range(3):
        scale *= math.hypot(m[0][j], m[1][j], m[2][j])
    det = _det3(m)
    if not (math.isfinite(det) and math.isfinite(scale) and scale > 0.0) or abs(det) <= _DEGEN * scale:
        raise CoordinateError("degenerate basis")
    if det < 0.0:
        raise CoordinateError("reflected basis")
    return m, [r[3] for r in rows[:3]], det


def make_affine(orientation, origin, pixel_spacing, step):
    o = _vec(orientation, 6, "orientation")
    p0 = _vec(origin, 3, "origin")
    row_sp, col_sp = _vec(pixel_spacing, 2, "pixel_spacing")
    st = _num(step, "step")
    if row_sp <= 0.0 or col_sp <= 0.0 or st <= 0.0:
        raise CoordinateError("spacing and step must be positive")
    u, v = o[:3], o[3:]
    for name, axis in (("column", u), ("row", v)):
        if not abs(math.hypot(*axis) - 1.0) <= TOL:
            raise CoordinateError(f"{name} direction is not unit length")
    if not abs(_dot(u, v)) <= TOL:
        raise CoordinateError("orientation axes are not orthogonal")
    n = _cross(u, v)
    n_len = math.hypot(*n)
    if not (math.isfinite(n_len) and n_len > _DEGEN):
        raise CoordinateError("degenerate slice normal")
    n = [x / n_len for x in n]
    cols = ([a * col_sp for a in u], [a * row_sp for a in v], [a * st for a in n])
    affine = [[cols[0][i], cols[1][i], cols[2][i], p0[i]] for i in range(3)]
    affine.append([0.0, 0.0, 0.0, 1.0])
    _require_finite([x for r in affine for x in r], "affine")
    _check_affine(affine)
    return affine


def to_scene(affine, index3):
    m, t, _ = _check_affine(affine)
    idx = _vec(index3, 3, "index3")
    lps = [_dot(m[i], idx) + t[i] for i in range(3)]
    out = [-lps[0] / 1000.0, -lps[1] / 1000.0, lps[2] / 1000.0]
    _require_finite(out, "scene coordinate")
    return out


def from_scene(affine, xyz):
    m, t, det = _check_affine(affine)
    s = _vec(xyz, 3, "xyz")
    d = [-s[0] * 1000.0 - t[0], -s[1] * 1000.0 - t[1], s[2] * 1000.0 - t[2]]
    _require_finite(d, "LPS offset")
    out = []
    for j in range(3):
        mj = [[d[i] if k == j else m[i][k] for k in range(3)] for i in range(3)]
        out.append(_det3(mj) / det)
    _require_finite(out, "index")
    return out


class TestCoordinateConversion(unittest.TestCase):
    AXIAL = [1, 0, 0, 0, 1, 0]

    def close(self, a, b, tol=1e-9):
        self.assertEqual(len(a), len(b))
        for x, y in zip(a, b):
            self.assertLessEqual(abs(x - y), tol, (a, b))

    def test_axial_spacing_order_and_sign_change(self):
        aff = make_affine(self.AXIAL, [10, 20, 30], [2, 3], 4)
        self.close(to_scene(aff, [1, 0, 0]), [-0.013, -0.020, 0.030])
        self.close(to_scene(aff, [0, 1, 0]), [-0.010, -0.022, 0.030])
        self.close(to_scene(aff, [1, 1, 1]), [-0.013, -0.022, 0.034])

    def test_oblique_forward_values(self):
        c, s = math.cos(math.pi / 6), math.sin(math.pi / 6)
        aff = make_affine([c, s, 0, 0, 0, -1], [0, 0, 0], [2, 3], 4)
        self.close(to_scene(aff, [1, 0, 0]), [-3 * c / 1000, -3 * s / 1000, 0.0])
        self.close(to_scene(aff, [0, 1, 0]), [0.0, 0.0, -0.002])
        self.close(to_scene(aff, [0, 0, 1]), [4 * s / 1000, -4 * c / 1000, 0.0])

    def test_oblique_round_trip(self):
        c, s = math.cos(0.4), math.sin(0.4)
        aff = make_affine([c, s, 0, 0, 0, -1], [-5, 7.5, 12], [0.7, 0.9], 1.25)
        idx = [2.5, -1.25, 7.0]
        self.close(from_scene(aff, to_scene(aff, idx)), idx)

    def test_independent_length_tolerance_with_long_cross_product(self):
        e = 1 + 0.8e-6
        aff = make_affine([e, 0, 0, 0, e, 0], [0, 0, 0], [1, 1], 4)
        self.assertLessEqual(abs(aff[2][2] - 4.0), 1e-12)
        idx = [100.0, -200.0, 3.0]
        self.close(from_scene(aff, to_scene(aff, idx)), idx)

    def test_inverse_undoes_non_orthonormal_accepted_map(self):
        aff = make_affine([1, 0, 0, 5e-7, 1, 0], [1, 2, 3], [1, 1], 1)
        idx = [100.0, 200.0, 3.0]
        self.close(from_scene(aff, to_scene(aff, idx)), idx)

    def test_no_automatic_flip(self):
        aff = make_affine([-1, 0, 0, 0, -1, 0], [0, 0, 0], [1, 1], 1)
        self.close(to_scene(aff, [1, 0, 0]), [0.001, 0.0, 0.0])
        self.close(to_scene(aff, [0, 0, 1]), [0.0, 0.0, 0.001])

    def test_rejects_axis_length_outside_tolerance(self):
        with self.assertRaises(CoordinateError):
            make_affine([1 + 1.2e-6, 0, 0, 0, 1, 0], [0, 0, 0], [1, 1], 1)
        with self.assertRaises(CoordinateError):
            make_affine([1, 0, 0, 0, 1 - 1.2e-6, 0], [0, 0, 0], [1, 1], 1)

    def test_rejects_non_orthogonal_and_parallel_axes(self):
        with self.assertRaises(CoordinateError):
            make_affine([1, 0, 0, 1.2e-6, 1, 0], [0, 0, 0], [1, 1], 1)
        with self.assertRaises(CoordinateError):
            make_affine([1, 0, 0, 1, 0, 0], [0, 0, 0], [1, 1], 1)

    def test_rejects_invalid_values_and_shapes(self):
        bad = [
            ([True, 0, 0, 0, 1, 0], [0, 0, 0], [1, 1], 1),
            (self.AXIAL, [0, 0, 0], [1, 1], True),
            (self.AXIAL, [0, float("nan"), 0], [1, 1], 1),
            (self.AXIAL, [0, 0, 0], [1, 1], float("inf")),
            (self.AXIAL, [0, 0, 0], [0, 1], 1),
            (self.AXIAL, [0, 0, 0], [1, -1], 1),
            (self.AXIAL, [0, 0, 0], [1, 1], 0),
            (self.AXIAL, [0, 0, 0], [1, 1], -2),
            (self.AXIAL[:5], [0, 0, 0], [1, 1], 1),
            (self.AXIAL, "abc", [1, 1], 1),
            (self.AXIAL, [0, 0, 0], [1, 1, 1], 1),
            (self.AXIAL, [0, 0, "0"], [1, 1], 1),
            (self.AXIAL, [0, 0, 0], [1, 1], 10 ** 400),
        ]
        for args in bad:
            with self.subTest(args=args), self.assertRaises(CoordinateError):
                make_affine(*args)

    def test_rejects_reflected_degenerate_and_malformed_affines(self):
        base = make_affine(self.AXIAL, [0, 0, 0], [1, 1], 1)
        reflected = [r[:] for r in base]
        degenerate = [r[:] for r in base]
        nonfinite = [r[:] for r in base]
        bottom = [r[:] for r in base]
        for i in range(3):
            reflected[i][2] = -reflected[i][2]
            degenerate[i][2] = 0.0
        nonfinite[0][3] = float("inf")
        bottom[3] = [0, 0, 1, 1]
        for aff in (reflected, degenerate, nonfinite, bottom, base[:3]):
            with self.subTest(aff=aff):
                with self.assertRaises(CoordinateError):
                    to_scene(aff, [0, 0, 0])
                with self.assertRaises(CoordinateError):
                    from_scene(aff, [0, 0, 0])

    def test_rejects_nonfinite_inputs_and_results(self):
        aff = make_affine(self.AXIAL, [0, 0, 0], [1, 3], 1)
        with self.assertRaises(CoordinateError):
            to_scene(aff, [1e308, 0, 0])
        with self.assertRaises(CoordinateError):
            to_scene(aff, [0, float("nan"), 0])
        with self.assertRaises(CoordinateError):
            from_scene(aff, [0, 0, float("inf")])
        with self.assertRaises(CoordinateError):
            from_scene(aff, [1e306, 0, 0])
        with self.assertRaises(CoordinateError):
            to_scene(aff, [0, 0, False])