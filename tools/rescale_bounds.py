"""Rescale value bounds for a synthetic, already geometrically admitted slice stack.

AS-113 / M1 readiness check for a recreational scan-to-art pilot. Numeric only:
no display windowing, no pixel allocation, no anatomical or clinical meaning.

Interface
---------
rescale_bounds(headers) -> dict
    headers: JSON list of 1..MAX_ROWS objects. Each object must contain
      BitsStored          int, 1..16
      PixelRepresentation int, 0 (unsigned) or 1 (two's complement signed)
      RescaleSlope        finite number > 0
      RescaleIntercept    finite number
    Booleans are rejected for every field. Other keys are ignored.

    Success: {"ok": True, "slices": int, "min": float, "max": float,
              "distinct_transforms": int, "fits_float32": bool}
      min/max is the union over slices of slope * stored + intercept evaluated
      at the theoretical stored-value endpoints. Slope > 0 makes each per-slice
      transform monotonically increasing, so endpoints map to endpoints.
    Failure: {"ok": False, "error": <fixed code>, "row": int | None}
      Codes are the E_* constants. Raw input values are never echoed.

Deterministic: same input gives the same result regardless of row order
except for the reported failing row index.
"""

import math
import unittest

MAX_ROWS = 4096
FLOAT32_MAX = 3.4028234663852886e38

E_HEADERS_TYPE = "E_HEADERS_TYPE"
E_EMPTY = "E_EMPTY"
E_TOO_MANY_ROWS = "E_TOO_MANY_ROWS"
E_ROW_TYPE = "E_ROW_TYPE"
E_BITS_STORED = "E_BITS_STORED"
E_PIXEL_REPRESENTATION = "E_PIXEL_REPRESENTATION"
E_SLOPE = "E_SLOPE"
E_INTERCEPT = "E_INTERCEPT"
E_OVERFLOW = "E_OVERFLOW"


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _finite_float(value):
    """Return value as a finite float, or None if not a finite JSON number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        result = float(value)
    except OverflowError:
        return None
    return result if math.isfinite(result) else None


def stored_interval(bits_stored, signed):
    """Theoretical inclusive stored-value interval for a validated bit depth."""
    if signed:
        return -(1 << (bits_stored - 1)), (1 << (bits_stored - 1)) - 1
    return 0, (1 << bits_stored) - 1


def scaled_interval(slope, intercept, low, high):
    """Map stored endpoints through a positive-slope linear transform."""
    return slope * low + intercept, slope * high + intercept


def _fail(code, row=None):
    return {"ok": False, "error": code, "row": row}


def _check_row(row):
    """Return (error_code, None) or (None, (bits, signed, slope, intercept))."""
    if not isinstance(row, dict):
        return E_ROW_TYPE, None
    bits = row.get("BitsStored")
    if not _is_int(bits) or not 1 <= bits <= 16:
        return E_BITS_STORED, None
    rep = row.get("PixelRepresentation")
    if not _is_int(rep) or rep not in (0, 1):
        return E_PIXEL_REPRESENTATION, None
    slope = _finite_float(row.get("RescaleSlope"))
    if slope is None or not slope > 0.0:
        return E_SLOPE, None
    intercept = _finite_float(row.get("RescaleIntercept"))
    if intercept is None:
        return E_INTERCEPT, None
    return None, (bits, rep == 1, slope, intercept + 0.0)


def rescale_bounds(headers):
    """Validate rescale headers and report the union of scaled value bounds."""
    if not isinstance(headers, list):
        return _fail(E_HEADERS_TYPE)
    if not headers:
        return _fail(E_EMPTY)
    if len(headers) > MAX_ROWS:
        return _fail(E_TOO_MANY_ROWS)
    overall_low = math.inf
    overall_high = -math.inf
    transforms = set()
    for index, row in enumerate(headers):
        code, parsed = _check_row(row)
        if code is not None:
            return _fail(code, index)
        bits, signed, slope, intercept = parsed
        low, high = scaled_interval(slope, intercept, *stored_interval(bits, signed))
        if not (math.isfinite(low) and math.isfinite(high)):
            return _fail(E_OVERFLOW, index)
        overall_low = min(overall_low, low)
        overall_high = max(overall_high, high)
        transforms.add((slope, intercept))
    return {
        "ok": True,
        "slices": len(headers),
        "min": overall_low + 0.0,
        "max": overall_high + 0.0,
        "distinct_transforms": len(transforms),
        "fits_float32": abs(overall_low) <= FLOAT32_MAX
        and abs(overall_high) <= FLOAT32_MAX,
    }


def _row(bits=12, rep=0, slope=1.0, intercept=0.0):
    return {"BitsStored": bits, "PixelRepresentation": rep,
            "RescaleSlope": slope, "RescaleIntercept": intercept}


class RescaleBoundsTests(unittest.TestCase):
    def assertFails(self, headers, code, row=0):
        self.assertEqual(rescale_bounds(headers), _fail(code, row))

    def test_unsigned_negative_intercept(self):
        r = rescale_bounds([_row(12, 0, 1, -1024)])
        self.assertTrue(r["ok"])
        self.assertEqual((r["min"], r["max"]), (-1024.0, 3071.0))
        self.assertEqual(r["distinct_transforms"], 1)
        self.assertTrue(r["fits_float32"])

    def test_signed_sixteen_and_one_bit(self):
        r = rescale_bounds([_row(16, 1)])
        self.assertEqual((r["min"], r["max"]), (-32768.0, 32767.0))
        r = rescale_bounds([_row(1, 1)])
        self.assertEqual((r["min"], r["max"]), (-1.0, 0.0))
        r = rescale_bounds([_row(1, 0)])
        self.assertEqual((r["min"], r["max"]), (0.0, 1.0))

    def test_per_slice_slope_variation_union(self):
        rows = [_row(12, 0, 1.0, -1024), _row(12, 0, 2.0, -1024),
                _row(12, 0, 0.5, -2000), _row(12, 0, 1.0, -1024)]
        r = rescale_bounds(rows)
        self.assertEqual((r["min"], r["max"]), (-2000.0, 7166.0))
        self.assertEqual(r["slices"], 4)
        self.assertEqual(r["distinct_transforms"], 3)

    def test_negative_zero_intercept_is_same_transform(self):
        r = rescale_bounds([_row(intercept=0.0), _row(intercept=-0.0), _row(slope=1)])
        self.assertEqual(r["distinct_transforms"], 1)
        self.assertEqual(math.copysign(1.0, r["min"]), 1.0)

    def test_monotonic_in_slope_and_ordered(self):
        previous = -math.inf
        for slope in (0.001, 0.5, 1, 3.25, 1e6):
            r = rescale_bounds([_row(16, 1, slope, -50.0)])
            self.assertLess(r["min"], r["max"])
            self.assertGreater(r["max"], previous)
            previous = r["max"]

    def test_deterministic_and_order_independent(self):
        rows = [_row(10, 1, 2.5, -7), _row(16, 0, 0.25, 3), _row(8, 0, 1, -100)]
        first = rescale_bounds(rows)
        self.assertEqual(first, rescale_bounds(list(reversed(rows))))
        self.assertEqual(first, rescale_bounds(rows))

    def test_float32_range_flag(self):
        r = rescale_bounds([_row(16, 0, 1e35, 0.0)])
        self.assertTrue(r["ok"])
        self.assertFalse(r["fits_float32"])
        r = rescale_bounds([_row(16, 1, 1.0, -3.4e38)])
        self.assertTrue(r["fits_float32"])

    def test_overflow_rejected(self):
        self.assertFails([_row(16, 0, 1e308, 0.0)], E_OVERFLOW)
        self.assertFails([_row(), _row(16, 1, 1e308, -1e308)], E_OVERFLOW, 1)

    def test_container_errors(self):
        self.assertEqual(rescale_bounds({"a": 1}), _fail(E_HEADERS_TYPE))
        self.assertEqual(rescale_bounds(None), _fail(E_HEADERS_TYPE))
        self.assertEqual(rescale_bounds([]), _fail(E_EMPTY))
        self.assertEqual(rescale_bounds([_row()] * (MAX_ROWS + 1)),
                         _fail(E_TOO_MANY_ROWS))
        self.assertFails([_row(), [1, 2]], E_ROW_TYPE, 1)

    def test_bits_stored_invalid(self):
        for bad in (0, 17, -1, 12.0, True, "12", None, 10 ** 400):
            self.assertFails([_row(bits=bad)], E_BITS_STORED)
        self.assertFails([{"PixelRepresentation": 0, "RescaleSlope": 1,
                           "RescaleIntercept": 0}], E_BITS_STORED)

    def test_pixel_representation_invalid(self):
        for bad in (2, -1, 1.0, False, True, "0", None):
            self.assertFails([_row(rep=bad)], E_PIXEL_REPRESENTATION)

    def test_slope_invalid(self):
        for bad in (0, 0.0, -0.0, -1.0, math.nan, math.inf, -math.inf,
                    True, "1", None, 10 ** 400, [1]):
            self.assertFails([_row(slope=bad)], E_SLOPE)

    def test_intercept_invalid(self):
        for bad in (math.nan, math.inf, -math.inf, False, "0", None,
                    -(10 ** 400), {"v": 0}):
            self.assertFails([_row(intercept=bad)], E_INTERCEPT)

    def test_errors_do_not_echo_input(self):
        marker = "SYNTH-MARKER-7731"
        for row in (_row(bits=marker), _row(slope=marker),
                    _row(intercept=marker), {marker: marker}):
            r = rescale_bounds([row])
            self.assertFalse(r["ok"])
            self.assertNotIn(marker, repr(r))
        self.assertNotIn("98765", repr(rescale_bounds([_row(intercept=98765 * 10 ** 400)])))