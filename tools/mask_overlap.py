"""Streaming binary-mask comparison on exactly matching synthetic voxel grids.

compare_masks(left, right, grid_a, grid_b) validates two grid dicts, each with
"shape" (list of three positive ints) and "affine" (4x4 list of finite int or
float entries in mm; bool is rejected). The bottom row must equal [0, 0, 0, 1]
and the 3x3 linear part must be invertible. Entries are converted exactly with
fractions.Fraction, so the determinant cannot underflow or overflow for tiny
floats or huge integers. The grids must match exactly in shape and affine.

left and right are one-shot iterators of non-empty bytes chunks, one byte per
voxel valued 0 or 1, with independent chunk boundaries. Both streams are read
in a single pass. At most one chunk per side is held, and each step converts
the overlapping slices into ints whose popcounts give the counts, so there are
no per-voxel objects. Reading stops at the first excess byte or chunk.

Failures raise ValueError with a fixed code from ERROR_CODES. The result has
n_left, n_right, intersection, unrounded dice = 2*I/(n_left+n_right), and
passed, which uses the exact integer test 1000*2*I >= 999*(n_left+n_right).
No accuracy or clinical claims are made.
"""
import math
import unittest
from fractions import Fraction

MAX_CHUNK_BYTES = 1 << 20
ERROR_CODES = frozenset({
    "invalid_grid", "invalid_affine", "singular_affine", "grid_mismatch",
    "invalid_stream", "invalid_chunk", "empty_chunk", "chunk_too_large",
    "nonbinary", "short_input", "excess_input", "empty_mask",
})
_END = object()


def _num(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise ValueError("invalid_grid")
    if isinstance(x, float) and not math.isfinite(x):
        raise ValueError("invalid_grid")
    return Fraction(x)


def _grid(g):
    if not isinstance(g, dict) or "shape" not in g or "affine" not in g:
        raise ValueError("invalid_grid")
    shape, affine = g["shape"], g["affine"]
    if not isinstance(shape, list) or len(shape) != 3:
        raise ValueError("invalid_grid")
    for d in shape:
        if isinstance(d, bool) or not isinstance(d, int) or d <= 0:
            raise ValueError("invalid_grid")
    if not isinstance(affine, list) or len(affine) != 4:
        raise ValueError("invalid_grid")
    for row in affine:
        if not isinstance(row, list) or len(row) != 4:
            raise ValueError("invalid_grid")
    m = [[_num(x) for x in row] for row in affine]
    if m[3] != [0, 0, 0, 1]:
        raise ValueError("invalid_affine")
    det = (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
           - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
           + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
    if det == 0:
        raise ValueError("singular_affine")
    return tuple(shape), m


def _checked(chunk):
    if type(chunk) is not bytes:
        raise ValueError("invalid_chunk")
    if not chunk:
        raise ValueError("empty_chunk")
    if len(chunk) > MAX_CHUNK_BYTES:
        raise ValueError("chunk_too_large")
    if max(chunk) > 1:
        raise ValueError("nonbinary")
    return chunk


class _Stream:
    __slots__ = ("_it", "_buf", "_pos")

    def __init__(self, it):
        try:
            ok = iter(it) is it
        except TypeError:
            ok = False
        if not ok:
            raise ValueError("invalid_stream")
        self._it, self._buf, self._pos = it, memoryview(b""), 0

    def available(self):
        return len(self._buf) - self._pos

    def fill(self):
        chunk = next(self._it, _END)
        if chunk is _END:
            raise ValueError("short_input")
        self._buf, self._pos = memoryview(_checked(chunk)), 0

    def take(self, n):
        view = self._buf[self._pos:self._pos + n]
        self._pos += n
        return int.from_bytes(view, "little")

    def finish(self):
        if self.available() or next(self._it, _END) is not _END:
            raise ValueError("excess_input")


def compare_masks(left, right, grid_a, grid_b):
    shape_a, aff_a = _grid(grid_a)
    shape_b, aff_b = _grid(grid_b)
    if shape_a != shape_b or aff_a != aff_b:
        raise ValueError("grid_mismatch")
    total = shape_a[0] * shape_a[1] * shape_a[2]
    ls, rs = _Stream(left), _Stream(right)
    n_left = n_right = inter = done = 0
    while done < total:
        if not ls.available():
            ls.fill()
        if not rs.available():
            rs.fill()
        n = min(ls.available(), rs.available(), total - done)
        a, b = ls.take(n), rs.take(n)
        n_left += a.bit_count()
        n_right += b.bit_count()
        inter += (a & b).bit_count()
        done += n
    ls.finish()
    rs.finish()
    if n_left == 0 or n_right == 0:
        raise ValueError("empty_mask")
    denom = n_left + n_right
    return {"n_left": n_left, "n_right": n_right, "intersection": inter,
            "dice": 2 * inter / denom, "passed": 2000 * inter >= 999 * denom}


def _g(shape, affine=None):
    if affine is None:
        affine = [[1.0, 0, 0, 0], [0, 1.0, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1]]
    return {"shape": list(shape), "affine": affine}


def _it(data, sizes=None):
    sizes = [len(data)] if sizes is None else sizes
    pos = 0
    for s in sizes:
        yield data[pos:pos + s]
        pos += s


class CompareMasksRegressionTests(unittest.TestCase):
    def _err(self, code, left, right, ga, gb=None):
        with self.assertRaises(ValueError) as cm:
            compare_masks(left, right, ga, ga if gb is None else gb)
        self.assertEqual(str(cm.exception), code)

    def test_identical_with_different_chunking(self):
        data = b"\x01\x00\x01\x01" * 6
        r = compare_masks(_it(data, [5, 7, 12]), _it(data, [1, 23]),
                          _g([2, 3, 4]), _g([2, 3, 4]))
        self.assertEqual((r["n_left"], r["n_right"], r["intersection"]), (18, 18, 18))
        self.assertEqual(r["dice"], 1.0)
        self.assertTrue(r["passed"])

    def test_exact_threshold_passes(self):
        left = b"\x01" * 1000 + b"\x00"
        right = b"\x01" * 999 + b"\x00\x01"
        r = compare_masks(_it(left, [300, 701]), _it(right), _g([1001, 1, 1]), _g([1001, 1, 1]))
        self.assertEqual(r["intersection"], 999)
        self.assertEqual(r["dice"], 0.999)
        self.assertTrue(r["passed"])

    def test_just_below_threshold_fails(self):
        left, right = b"\x01" * 1000, b"\x01" * 998 + b"\x00\x00"
        r = compare_masks(_it(left), _it(right, [999, 1]), _g([10, 10, 10]), _g([10, 10, 10]))
        self.assertEqual(r["dice"], 1996 / 1998)
        self.assertFalse(r["passed"])

    def test_tiny_and_huge_entries_accepted(self):
        tiny = [[1e-200, 0, 0, 0], [0, 1e-200, 0, 0], [0, 0, 1e-200, 0], [0, 0, 0, 1]]
        big = 10 ** 400
        huge = [[big, 0, 0, 0], [0, big, 0, 0], [0, 0, big, 0], [0, 0, 0, 1]]
        for aff in (tiny, huge):
            r = compare_masks(_it(b"\x01"), _it(b"\x01"), _g([1, 1, 1], aff), _g([1, 1, 1], aff))
            self.assertTrue(r["passed"])

    def test_stops_on_excess_chunk(self):
        def gen():
            yield b"\x01\x01"
            yield b"\x00"
            raise AssertionError("read past first excess chunk")
        self._err("excess_input", gen(), _it(b"\x01\x01"), _g([2, 1, 1]))

    def test_excess_within_chunk(self):
        self._err("excess_input", _it(b"\x01\x01\x00"), _it(b"\x01\x01"), _g([2, 1, 1]))

    def test_short_input(self):
        self._err("short_input", _it(b"\x01\x01"), _it(b"\x01"), _g([2, 1, 1]))

    def test_chunk_errors(self):
        g = _g([2, 1, 1])
        self._err("empty_chunk", _it(b"\x01\x01", [0, 2]), _it(b"\x01\x01"), g)
        self._err("nonbinary", _it(b"\x01\x02"), _it(b"\x01\x01"), g)
        self._err("invalid_chunk", iter([bytearray(b"\x01\x01")]), _it(b"\x01\x01"), g)
        self._err("invalid_stream", [b"\x01\x01"], _it(b"\x01\x01"), g)
        n = MAX_CHUNK_BYTES + 1
        self._err("chunk_too_large", _it(b"\x01" * n), _it(b"\x01" * n), _g([n, 1, 1]))

    def test_empty_mask(self):
        self._err("empty_mask", _it(b"\x00\x00"), _it(b"\x01\x00"), _g([2, 1, 1]))

    def test_invalid_grids(self):
        s = (_it(b"\x01"), _it(b"\x01"))
        bad = [{"shape": [1, 1, 1]}, _g([1, 1]), _g([0, 1, 1]), _g([True, 1, 1]),
               _g([1, 1, 1], [[True, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]),
               _g([1, 1, 1], [[math.nan, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]),
               _g([1, 1, 1], [[math.inf, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]),
               _g([1, 1, 1], [[1, 0, 0], [0, 1, 0], [0, 0, 1], [0, 0, 0]])]
        for g in bad:
            self._err("invalid_grid", *s, g)

    def test_bottom_row_and_singular(self):
        s = (_it(b"\x01"), _it(b"\x01"))
        self._err("invalid_affine", *s,
                  _g([1, 1, 1], [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 2]]))
        big = 10 ** 400
        self._err("singular_affine", *s,
                  _g([1, 1, 1], [[big, big, 0, 0], [big, big, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]))

    def test_grid_mismatch(self):
        s = (_it(b"\x01\x01"), _it(b"\x01\x01"))
        self._err("grid_mismatch", *s, _g([2, 1, 1]), _g([1, 2, 1]))
        nudged = [[math.nextafter(1.0, 2.0), 0, 0, 0], [0, 1.0, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1]]
        self._err("grid_mismatch", *s, _g([2, 1, 1]), _g([2, 1, 1], nudged))