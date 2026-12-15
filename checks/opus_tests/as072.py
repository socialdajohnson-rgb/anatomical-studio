import unittest
import itertools
import math
import copy
import random
from fractions import Fraction

# AS-022 regression suite: streaming equivalence of compare_masks across chunkings.
# Ambiguities: Dice taken as 2*I/(n_left+n_right); "passed" iff 1000*2*I >= 999*(n_left+n_right).
# Error codes are unspecified, so only ValueError and a short message are asserted.
# Result dict must contain the five named keys; extra keys are not judged.

KEYS = ("n_left", "n_right", "intersection", "dice", "passed")
AFF = [[2.0, 0, 0, 1], [0, 3.0, 0, 2], [0, 0, 1.5, 3], [0, 0, 0, 1]]


def grid(shape):
    return {"shape": list(shape), "affine": copy.deepcopy(AFF)}


def cuts(n, mask):
    # Composition of n chosen by a cut bitmask; never yields empty pieces.
    sizes, run = [], 1
    for i in range(n - 1):
        if (mask >> i) & 1:
            sizes.append(run)
            run = 1
        else:
            run += 1
    return sizes + [run]


def chunked(n, k):
    return [k] * (n // k) + ([n % k] if n % k else [])


class OneShot:
    """Destructive iterator that counts pulls and can enforce a pull cap."""

    def __init__(self, chunks, cap=None):
        self._it, self.pulls, self.cap = iter(chunks), 0, cap

    def __iter__(self):
        return self

    def __next__(self):
        self.pulls += 1
        if self.cap is not None and self.pulls > self.cap:
            raise RuntimeError("overread")
        return next(self._it)


def split(bits, sizes):
    data, out, pos = bytes(bits), [], 0
    for s in sizes:
        out.append(data[pos:pos + s])
        pos += s
    return out


def stream(bits, sizes):
    return OneShot(split(bits, sizes))


def oracle(a, b):
    nl, nr = sum(a), sum(b)
    i = sum(x & y for x, y in zip(a, b))
    return nl, nr, i, Fraction(2 * i, nl + nr), 2000 * i >= 999 * (nl + nr)


def bits4(v):
    return [(v >> k) & 1 for k in range(4)]


class _Base(unittest.TestCase):
    def check(self, tag, a, b, sa, sb, shape=None):
        shape = shape or [1, 1, len(a)]
        r = subject.compare_masks(stream(a, sa), stream(b, sb), grid(shape), grid(shape))
        nl, nr, i, d, p = oracle(a, b)
        for k in KEYS:
            self.assertIn(k, r, tag)
        self.assertEqual((r["n_left"], r["n_right"], r["intersection"]), (nl, nr, i), tag)
        self.assertLessEqual(abs(Fraction(r["dice"]) - d), Fraction(1, 10**12), tag)
        self.assertIsInstance(r["passed"], bool, tag)
        self.assertIs(r["passed"], p, tag)
        return r

    def rejects(self, tag, left, right, ga, gb):
        with self.assertRaises(ValueError, msg=tag) as cm:
            subject.compare_masks(left, right, ga, gb)
        self.assertLessEqual(len(str(cm.exception)), 120, tag)  # assumed short fixed code


class StreamingEquivalenceTest(_Base):
    def test_control_exact_boundary_passes(self):
        a, b = [1] * 1000 + [0], [0] + [1] * 1000  # I=999, L=R=1000 -> exactly 999/1000
        r = self.check("boundary", a, b, chunked(1001, 7), chunked(1001, 13))
        self.assertIs(r["passed"], True, "boundary")

    def test_one_bit_below_boundary_fails(self):
        a, b = [1] * 1000 + [0], [0, 0] + [1] * 999  # I=998 -> 1996/1999 < 0.999
        r = self.check("below", a, b, chunked(1001, 13), chunked(1001, 7))
        self.assertIs(r["passed"], False, "below")
        self.assertLess(Fraction(r["dice"]), Fraction(999, 1000), "below")

    def test_identical_masks_dice_one(self):
        a = [1, 0, 1, 1, 0, 1]
        r = self.check("ident", a, a, [6], [1] * 6)
        self.assertEqual(Fraction(r["dice"]), 1, "ident")

    def test_exhaustive_pairs_4bit(self):
        for ia, ib in itertools.product(range(16), repeat=2):
            a, b, tag = bits4(ia), bits4(ib), f"pair{ia}-{ib}"
            sa, sb = cuts(4, ia % 8), cuts(4, (3 * ib + ia) % 8)
            if not ia or not ib:
                self.rejects(tag, stream(a, sa), stream(b, sb), grid([1, 1, 4]), grid([1, 1, 4]))
            else:
                self.check(tag, a, b, sa, sb, [1, 2, 2])

    def test_all_chunkings_equivalent(self):
        for p, (va, vb) in enumerate([(0b1011, 0b0111), (0b1111, 0b1111), (0b0001, 0b1000)]):
            first = None
            for ma, mb in itertools.product(range(8), repeat=2):
                tag = f"chunk{p}:{ma}-{mb}"
                r = self.check(tag, bits4(va), bits4(vb), cuts(4, ma), cuts(4, mb))
                got = tuple(r[k] for k in KEYS)
                first = first or got
                self.assertEqual(got, first, tag)

    def test_seeded_random_and_symmetry(self):
        rng = random.Random(22072)
        for t in range(60):
            dens = rng.random()
            a = [int(rng.random() < dens) for _ in range(24)]
            b = [int(rng.random() < dens) for _ in range(24)]
            a[rng.randrange(24)] = b[rng.randrange(24)] = 1
            sa, sb = cuts(24, rng.getrandbits(23)), cuts(24, rng.getrandbits(23))
            r = self.check(f"rnd{t}", a, b, sa, sb, [2, 3, 4])
            s = self.check(f"rnd{t}s", b, a, sb, sa, [2, 3, 4])
            self.assertEqual((r["n_left"], r["n_right"]), (s["n_right"], s["n_left"]), f"rnd{t}")
            self.assertEqual(r["dice"], s["dice"], f"rnd{t}")


class RejectionTest(_Base):
    A = [1, 0, 1, 1, 0, 1]
    G = [1, 1, 6]

    def test_invalid_lengths(self):
        a, g = self.A, self.G
        cases = [(a[:5], a), (a, a[:5]), (a + [0], a), (a, a + [1]), (a[:5], a[:5]), (a + [1], a + [1])]
        for k, (x, y) in enumerate(cases):
            self.rejects(f"len{k}", stream(x, [len(x)]), stream(y, [1] * len(y)), grid(g), grid(g))

    def test_excess_stops_early(self):
        n = 6
        for side in range(2):
            inf = OneShot(itertools.repeat(b"\x01"), cap=n + 2)
            ok = stream([1] * n, [n])
            args = (inf, ok) if side == 0 else (ok, inf)
            try:
                subject.compare_masks(*args, grid(self.G), grid(self.G))
            except ValueError:
                pass
            except RuntimeError:
                self.fail(f"excess{side}:overread")
            else:
                self.fail(f"excess{side}:accepted")
            self.assertLessEqual(inf.pulls, n + 2, f"excess{side}")

    def test_malformed_chunks(self):
        bad = [b"\x02", b"1", b"\xff", "\x01", 1, None]
        for side, (k, v) in itertools.product(range(2), enumerate(bad + ["EMPTY_MID", "EMPTY_END"])):
            ch = split(self.A, [2, 1, 3])
            if v == "EMPTY_MID":
                ch.insert(1, b"")
            elif v == "EMPTY_END":
                ch.append(b"")
            else:
                ch[1] = v
            good = stream(self.A, [3, 3])
            args = (OneShot(ch), good) if side == 0 else (good, OneShot(ch))
            self.rejects(f"mal{side}:{k}", *args, grid(self.G), grid(self.G))

    def test_empty_masks(self):
        z, a = [0] * 6, self.A
        for k, (x, y) in enumerate([(z, a), (a, z), (z, z)]):
            self.rejects(f"empty{k}", stream(x, [6]), stream(y, [2, 4]), grid(self.G), grid(self.G))

    def test_grid_negatives(self):
        self.check("gridctl", self.A, self.A, [6], [3, 3])  # passing control for one-change grids

        def aff(r, c, v):
            def f(g):
                g["affine"][r][c] = v
            return f

        def shp(v):
            def f(g):
                g["shape"] = v
            return f

        def drop_row(g):
            g["affine"] = g["affine"][:3]

        # (mutation, applied to both grids?) both=True isolates validity from disagreement.
        muts = [(shp([1, 6, 1]), False), (aff(0, 3, 1.5), False), (aff(1, 1, 3.0000001), False),
                (aff(3, 3, 2), True), (aff(3, 0, 1), True), (aff(0, 0, 0), True),
                (aff(1, 1, 0), True), (aff(2, 2, math.nan), True), (aff(0, 3, math.inf), True),
                (shp([1, 0, 6]), True), (shp([1, -1, 6]), True), (shp([6, 1]), True),
                (shp([1, 1, 6.0]), True), (drop_row, True)]
        # A shear alone preserves the determinant. Check that case separately.
        shear = grid([1, 2, 3])
        shear["affine"][1][0] = 4.0
        ok = subject.compare_masks(stream(self.A, [6]), stream(self.A, [6]), shear, copy.deepcopy(shear))
        self.assertTrue(ok["passed"])
        for k, (m, both) in enumerate(muts):
            ga, gb = grid(self.G), grid(self.G)
            m(gb)
            if both:
                m(ga)
            self.rejects(f"grid{k}", stream(self.A, [6]), stream(self.A, [3, 3]), ga, gb)
