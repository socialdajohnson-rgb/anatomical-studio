"""Order synthetic slice headers by projected position for a recreational scan-to-art pilot (AS-112, M1 readiness).

Interface:
    order_slices(headers) -> {"order": [int, ...], "median_step": float, "max_residual": float}

    headers: a JSON list of 3..4096 dicts, each holding the keys
      "ImageOrientationPatient": six numbers (row unit vector, then column unit vector),
      "ImagePositionPatient":    three numbers in millimeters,
      "PixelSpacing":            two positive numbers [row, column] in millimeters.

    Rules: numbers must be finite int or float (bool is rejected). Each orientation must be
    orthonormal within 1e-6 and match every other slice within 1e-6. Spacing must be positive
    and identical across slices. Positions are projected on the normalized
    cross product row x col. The in-plane offset from the first ordered slice must stay
    <= 0.5 mm. Neighbouring positions must differ by >= 0.01 mm. Each step must lie within
    max(0.05 mm, 1% of the median step) of that median. There is no interpolation.

    "order" lists input indices in increasing projected position. "max_residual" is the
    largest absolute deviation of a step from the median step.

    Invalid data raises ValueError with one fixed code from ERROR_CODES. Input values never
    appear in error messages. Results are deterministic. Synthetic data only. No clinical use.
"""
import math
import statistics
import unittest

ERROR_CODES = frozenset({
    "invalid_input", "invalid_count", "invalid_number", "invalid_orientation",
    "inconsistent_orientation", "invalid_spacing", "inconsistent_spacing",
    "duplicate_position", "in_plane_drift", "non_uniform_step", "non_finite_result",
})
_ORTHO_TOL, _DUP_TOL, _DRIFT_TOL = 1e-6, 0.01, 0.5
_MIN_SLICES, _MAX_SLICES = 3, 4096


def _fail(code):
    raise ValueError(code)


def _num(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _fail("invalid_number")
    try:
        result = float(value)
    except OverflowError:
        result = math.inf
    if not math.isfinite(result):
        _fail("invalid_number")
    return result


def _vector(header, key, length):
    raw = header.get(key)
    if not isinstance(raw, list) or len(raw) != length:
        _fail("invalid_input")
    return tuple(_num(v) for v in raw)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _finite(*values):
    if not all(math.isfinite(v) for v in values):
        _fail("non_finite_result")


def _check_orientation(iop):
    row, col = iop[:3], iop[3:]
    for value in (math.hypot(*row) - 1.0, math.hypot(*col) - 1.0, _dot(row, col)):
        if not math.isfinite(value) or abs(value) > _ORTHO_TOL:
            _fail("invalid_orientation")
    return row, col


def order_slices(headers):
    """Return the projected order, median step and maximum step residual. See module docstring."""
    if not isinstance(headers, list):
        _fail("invalid_input")
    if not _MIN_SLICES <= len(headers) <= _MAX_SLICES:
        _fail("invalid_count")
    if not all(isinstance(h, dict) for h in headers):
        _fail("invalid_input")
    parsed = [(_vector(h, "ImageOrientationPatient", 6), _vector(h, "ImagePositionPatient", 3),
               _vector(h, "PixelSpacing", 2)) for h in headers]
    # Whole-stack ranges and a deterministic basis make the verdict independent
    # of which file happened to be listed first.
    orientations = [record[0] for record in parsed]
    ref_iop, ref_spacing = min(orientations), parsed[0][2]
    row, col = _check_orientation(ref_iop)
    if min(ref_spacing) <= 0.0:
        _fail("invalid_spacing")
    for iop, _, spacing in parsed:
        _check_orientation(iop)
        if min(spacing) <= 0.0:
            _fail("invalid_spacing")
        if spacing != ref_spacing:
            _fail("inconsistent_spacing")
    if any(max(axis)-min(axis) > _ORTHO_TOL for axis in zip(*orientations)):
        _fail("inconsistent_orientation")
    cross = (row[1] * col[2] - row[2] * col[1], row[2] * col[0] - row[0] * col[2],
             row[0] * col[1] - row[1] * col[0])
    norm = math.sqrt(_dot(cross, cross))
    if not norm > 0.5:
        _fail("invalid_orientation")
    normal = tuple(c / norm for c in cross)
    coords = []
    for index, (_, pos, _) in enumerate(parsed):
        z, u, v = _dot(pos, normal), _dot(pos, row), _dot(pos, col)
        _finite(z, u, v)
        coords.append((z, index, u, v))
    coords.sort()
    _, _, u0, v0 = coords[0]
    for _, _, u, v in coords:
        drift = math.hypot(u - u0, v - v0)
        _finite(drift)
        if drift > _DRIFT_TOL:
            _fail("in_plane_drift")
    steps = [b[0] - a[0] for a, b in zip(coords, coords[1:])]
    _finite(*steps)
    if min(steps) < _DUP_TOL:
        _fail("duplicate_position")
    median = statistics.median(steps)
    residual = max(abs(s - median) for s in steps)
    _finite(median, residual)
    if residual > max(0.05, 0.01 * median):
        _fail("non_uniform_step")
    return {"order": [c[1] for c in coords], "median_step": median, "max_residual": residual}


AXIAL = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0]
OBLIQUE = [1 / 3, 2 / 3, 2 / 3, 2 / 3, 1 / 3, -2 / 3]  # normal = (-2, 2, -1) / 3
OBLIQUE_NORMAL = (-2 / 3, 2 / 3, -1 / 3)


def _hdr(pos, iop=AXIAL, spacing=(0.7, 0.7)):
    return {"ImageOrientationPatient": list(iop), "ImagePositionPatient": list(pos),
            "PixelSpacing": list(spacing)}


def _stack(zs, iop=AXIAL, normal=(0.0, 0.0, 1.0), origin=(10.0, -20.0, 5.0)):
    return [_hdr([o + z * n for o, n in zip(origin, normal)], iop) for z in zs]


class OrderSlicesTest(unittest.TestCase):
    def assertCode(self, code, headers):
        with self.assertRaises(ValueError) as ctx:
            order_slices(headers)
        self.assertEqual(str(ctx.exception), code)
        self.assertIn(code, ERROR_CODES)

    def test_axial_shuffled(self):
        out = order_slices(_stack([5.0, 0.0, 10.0, 2.5, 7.5]))
        self.assertEqual(out["order"], [1, 3, 0, 4, 2])
        self.assertAlmostEqual(out["median_step"], 2.5)
        self.assertAlmostEqual(out["max_residual"], 0.0)

    def test_reversed_normal(self):
        iop = [0.0, 1.0, 0.0, 1.0, 0.0, 0.0]  # normal = (0, 0, -1)
        headers = [_hdr([0.0, 0.0, z], iop) for z in (0.0, 1.0, 2.0, 3.0)]
        self.assertEqual(order_slices(headers)["order"], [3, 2, 1, 0])

    def test_asymmetric_oblique(self):
        out = order_slices(_stack([3.0, -1.5, 0.0, 1.5, 4.5], OBLIQUE, OBLIQUE_NORMAL))
        self.assertEqual(out["order"], [1, 2, 3, 0, 4])
        self.assertAlmostEqual(out["median_step"], 1.5, places=9)

    def test_jitter_within_tolerance_and_deterministic(self):
        headers = _stack([0.0, 2.52, 5.0, 7.49, 10.0])
        first, second = order_slices(headers), order_slices(headers)
        self.assertEqual(first, second)
        self.assertAlmostEqual(first["max_residual"], 0.02, places=9)

    def test_gap_rejected(self):
        self.assertCode("non_uniform_step", _stack([0.0, 2.5, 5.0, 10.0, 12.5]))

    def test_duplicate_rejected(self):
        self.assertCode("duplicate_position", _stack([0.0, 2.5, 2.505, 5.0]))

    def test_in_plane_drift_rejected(self):
        headers = _stack([0.0, 1.0, 2.0])
        headers[2]["ImagePositionPatient"][0] += 0.6
        self.assertCode("in_plane_drift", headers)

    def test_count_and_shape(self):
        self.assertCode("invalid_count", _stack([0.0, 1.0]))
        self.assertCode("invalid_input", {"a": 1})
        self.assertCode("invalid_input", [1, 2, 3])
        bad = _stack([0.0, 1.0, 2.0])
        bad[1]["PixelSpacing"] = [0.7]
        self.assertCode("invalid_input", bad)

    def test_bad_numbers(self):
        for value in (True, float("nan"), float("inf"), 10 ** 400, "1.0", None):
            headers = _stack([0.0, 1.0, 2.0])
            headers[1]["ImagePositionPatient"][2] = value
            self.assertCode("invalid_number", headers)

    def test_orientation_checks(self):
        self.assertCode("invalid_orientation",
                        [_hdr([0, 0, z], [1, 0, 0, 0.1, 1, 0]) for z in (0, 1, 2)])
        headers = _stack([0.0, 1.0, 2.0])
        headers[2]["ImageOrientationPatient"] = [0.0, 1.0, 0.0, 1.0, 0.0, 0.0]
        self.assertCode("inconsistent_orientation", headers)

    def test_spacing_checks(self):
        self.assertCode("invalid_spacing", [_hdr([0, 0, z], spacing=(0.0, 0.7)) for z in (0, 1, 2)])
        headers = _stack([0.0, 1.0, 2.0])
        headers[1]["PixelSpacing"] = [0.7, 0.8]
        self.assertCode("inconsistent_spacing", headers)

    def test_finite_extremes(self):
        tiny = [_hdr([1e308, -1e308, z], spacing=(5e-324, 5e-324)) for z in (0.0, 1.0, 2.0)]
        self.assertEqual(order_slices(tiny)["order"], [0, 1, 2])
        self.assertCode("duplicate_position", _stack([0.0, 2.5, 5.0], origin=(0.0, 0.0, 1e300)))
        huge = [_hdr([1.7e308, 1.7e308, 1.7e308], OBLIQUE) for _ in range(3)]
        self.assertCode("non_finite_result", huge)

    def test_errors_do_not_echo_input(self):
        headers = _stack([0.0, 1.0, 2.0])
        headers[0]["ImagePositionPatient"][0] = "SECRET-123"
        with self.assertRaises(ValueError) as ctx:
            order_slices(headers)
        self.assertNotIn("SECRET", str(ctx.exception))
